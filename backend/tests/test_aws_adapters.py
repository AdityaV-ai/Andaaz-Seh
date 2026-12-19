"""AWS adapters and Lambda handlers, tested without real AWS (moto and botocore Stubber)."""

from __future__ import annotations

import json
from types import SimpleNamespace

import boto3
import pytest
from botocore.stub import Stubber
from conftest import ALOO_GOBHI, make_service
from moto import mock_aws

from andaaz.adapters.s3_storage import S3BlobStorage
from andaaz.adapters.schedulers import LambdaScheduler
from andaaz.adapters.transcribers import AwsTranscriber, job_name, recipe_id_from_job
from andaaz.extraction.bedrock_extractor import SYSTEM_PROMPT, BedrockExtractor
from andaaz.ports import ExtractionError, JobState
from andaaz.schema import ExtractedRecipe
from andaaz.settings import Settings
from andaaz.status import Status
from andaaz.transcript import TranscriptParseError, parse_transcribe_output

TRANSCRIBE_OUTPUT = json.dumps({
    "jobName": "andaaz-x", "status": "COMPLETED",
    "results": {
        "transcripts": [{"transcript": "Do chammach tel garam karo."}],
        "language_codes": [{"language_code": "en-IN", "duration_in_seconds": 3.0},
                           {"language_code": "hi-IN", "duration_in_seconds": 41.5}],
        "items": [],
    },
})


@pytest.fixture
def s3_storage():
    with mock_aws():
        s3 = boto3.client("s3", region_name="ap-south-1")
        s3.create_bucket(Bucket="andaaz-test", CreateBucketConfiguration={"LocationConstraint": "ap-south-1"})
        yield S3BlobStorage(s3, "andaaz-test")


class TestTranscriptParsing:
    def test_multi_language_output(self):
        text, langs = parse_transcribe_output(TRANSCRIBE_OUTPUT)
        assert text == "Do chammach tel garam karo." and langs == ["hi-IN", "en-IN"]

    def test_single_language_output(self):
        raw = json.dumps({"results": {"transcripts": [{"transcript": "hi"}], "language_code": "hi-IN"}})
        assert parse_transcribe_output(raw) == ("hi", ["hi-IN"])

    def test_garbage(self):
        with pytest.raises(TranscriptParseError):
            parse_transcribe_output(b"not json")


class TestS3Storage:
    def test_presigned_put_and_io(self, s3_storage):
        target = s3_storage.upload_target("audio/abc.webm", "audio/webm", 123)
        assert target.method == "PUT" and "X-Amz-Signature" in target.url and "andaaz-test" in target.url
        assert target.headers == {"Content-Type": "audio/webm"}
        assert not s3_storage.exists("audio/abc.webm")
        s3_storage.write_bytes("audio/abc.webm", b"12345", "audio/webm")
        assert s3_storage.exists("audio/abc.webm") and s3_storage.size("audio/abc.webm") == 5
        assert s3_storage.read_bytes("audio/abc.webm") == b"12345"
        assert s3_storage.uri("audio/abc.webm") == "s3://andaaz-test/audio/abc.webm"


class TestAwsTranscriber:
    def make(self, s3_storage):
        client = boto3.client("transcribe", region_name="ap-south-1")
        return AwsTranscriber(client, s3_storage, ["en-IN", "hi-IN"]), Stubber(client)

    def test_start_uses_multi_language_identification(self, s3_storage):
        t, stub = self.make(s3_storage)
        stub.add_response("start_transcription_job", {"TranscriptionJob": {}}, {
            "TranscriptionJobName": "andaaz-rid1", "Media": {"MediaFileUri": "s3://andaaz-test/audio/rid1.webm"},
            "MediaFormat": "webm", "OutputBucketName": "andaaz-test", "OutputKey": "transcripts/rid1.json",
            "IdentifyMultipleLanguages": True, "LanguageOptions": ["en-IN", "hi-IN"],
        })
        with stub:
            t.start("rid1", "audio/rid1.webm", "audio/webm;codecs=opus")
        stub.assert_no_pending_responses()

    def test_start_is_idempotent(self, s3_storage):
        t, stub = self.make(s3_storage)
        stub.add_client_error("start_transcription_job", service_error_code="ConflictException")
        with stub:
            t.start("rid1", "audio/rid1.mp3", "audio/mpeg")

    def test_result_states(self, s3_storage):
        t, stub = self.make(s3_storage)
        s3_storage.write_bytes("transcripts/rid1.json", TRANSCRIBE_OUTPUT.encode(), "application/json")
        for status, extra in (("IN_PROGRESS", {}), ("FAILED", {"FailureReason": "Unsupported media"}), ("COMPLETED", {})):
            stub.add_response("get_transcription_job", {"TranscriptionJob": {"TranscriptionJobStatus": status, **extra}},
                              {"TranscriptionJobName": "andaaz-rid1"})
        with stub:
            assert t.result("rid1").state == JobState.RUNNING
            failed = t.result("rid1")
            assert failed.state == JobState.FAILED and failed.failure_reason == "Unsupported media"
            done = t.result("rid1")
            assert done.state == JobState.COMPLETED and done.languages == ["hi-IN", "en-IN"]

    def test_job_names(self):
        assert recipe_id_from_job(job_name("abc")) == "abc"
        assert recipe_id_from_job("someone-elses-job") is None


class TestBedrockExtractor:
    def agent_returning(self, *outputs):
        calls = []
        seq = list(outputs)

        def factory():
            def agent(prompt, structured_output_model):
                calls.append((prompt, structured_output_model))
                item = seq.pop(0)
                if isinstance(item, Exception):
                    raise item
                return SimpleNamespace(structured_output=item)
            return agent
        return factory, calls

    def test_returns_structured_output(self):
        good = ExtractedRecipe(dish_name="Dal")
        factory, calls = self.agent_returning(good)
        out = BedrockExtractor("m", "ap-south-1", agent_factory=factory).extract("some transcript")
        assert out == good and calls[0][1] is ExtractedRecipe and "<transcript>" in calls[0][0]

    def test_retries_once_then_succeeds(self):
        factory, calls = self.agent_returning(ValueError("bad json"), ExtractedRecipe())
        BedrockExtractor("m", "r", agent_factory=factory).extract("t")
        assert len(calls) == 2

    def test_two_failures_raise_readable_error(self):
        factory, calls = self.agent_returning(ValueError("x"), RuntimeError("throttled"))
        with pytest.raises(ExtractionError) as e:
            BedrockExtractor("m", "r", agent_factory=factory).extract("t")
        assert len(calls) == 2 and e.value.code == "EXTRACTION_FAILED"

    def test_permanent_error_is_not_retried(self):
        err = Exception("denied")
        err.response = {"Error": {"Code": "AccessDeniedException"}}
        factory, calls = self.agent_returning(err, ExtractedRecipe())
        with pytest.raises(ExtractionError):
            BedrockExtractor("m", "r", agent_factory=factory).extract("t")
        assert len(calls) == 1

    def test_prompt_states_honesty_rules(self):
        assert "Never add an ingredient" in SYSTEM_PROMPT and "source_quote" in SYSTEM_PROMPT


class TestSchedulersAndSettings:
    def test_lambda_scheduler_invokes_async(self):
        client = boto3.client("lambda", region_name="ap-south-1")
        stub = Stubber(client)
        stub.add_response("invoke", {"StatusCode": 202}, {
            "FunctionName": "structurer", "InvocationType": "Event",
            "Payload": json.dumps({"action": "structure", "recipe_id": "r1"}).encode(),
        })
        with stub:
            LambdaScheduler(client, "structurer").structure_later("r1")

    @pytest.mark.parametrize("kwargs", [
        {"repository": "dynamodb"}, {"storage": "s3"}, {"transcriber": "aws"},
        {"scheduler": "lambda"}, {"extractor": "gpt"},
    ])
    def test_invalid_settings_are_rejected(self, kwargs):
        with pytest.raises(ValueError):
            Settings(**kwargs).validate()


class TestLambdaHandlers:
    @pytest.fixture
    def handlers(self, tmp_path, monkeypatch):
        import andaaz.aws_handlers as h
        from conftest import FakeTranscriber
        from andaaz.container import Container

        from conftest import make_community

        service = make_service(tmp_path, transcriber=FakeTranscriber())
        container = Container(settings=Settings(), service=service, community=make_community(tmp_path, service))
        monkeypatch.setattr(h, "_container", container)
        return h, service

    def test_s3_event_then_eventbridge_event(self, handlers):
        h, service = handlers
        from andaaz.adapters.schedulers import InlineScheduler

        class NoWatch(InlineScheduler):
            def watch_transcription(self, recipe_id):
                return None

        service.scheduler = NoWatch()
        service.scheduler.service = service
        record, _ = service.create_audio("audio/mpeg", 5)
        service.storage.write_bytes(record.audio_key, b"12345", "audio/mpeg")
        h.upload_handler({"Records": [{"s3": {"object": {"key": record.audio_key.replace("/", "%2F")}}}]}, None)
        assert service.get(record.recipe_id).status == Status.TRANSCRIBING

        event = {"source": "aws.transcribe", "detail-type": "Transcribe Job State Change",
                 "detail": {"TranscriptionJobName": job_name(record.recipe_id), "TranscriptionJobStatus": "COMPLETED"}}
        h.structure_handler(event, None)
        assert service.get(record.recipe_id).status == Status.READY

    def test_direct_structure_invocation_and_foreign_jobs(self, handlers):
        h, service = handlers
        from conftest import ManualScheduler
        service.scheduler = ManualScheduler()
        service.scheduler.service = service
        rec = service.create_text(ALOO_GOBHI)
        h.structure_handler({"action": "structure", "recipe_id": rec.recipe_id}, None)
        assert service.get(rec.recipe_id).status == Status.READY
        h.structure_handler({"detail": {"TranscriptionJobName": "not-ours"}}, None)
        h.structure_handler({"action": "structure", "recipe_id": "01zzzzzzzzzzzzzzzzzzzzzzzz"}, None)

    def test_api_handler_serves_http_api_events(self, handlers):
        h, _ = handlers
        event = {
            "version": "2.0", "routeKey": "$default", "rawPath": "/api/health", "rawQueryString": "",
            "headers": {"host": "x.execute-api.ap-south-1.amazonaws.com"},
            "requestContext": {"http": {"method": "GET", "path": "/api/health", "sourceIp": "1.2.3.4", "protocol": "HTTP/1.1"},
                               "stage": "$default", "requestId": "r", "accountId": "1", "apiId": "x", "domainName": "x", "time": "", "timeEpoch": 0},
            "isBase64Encoded": False,
        }
        h._api = None
        resp = h.api_handler(event, SimpleNamespace(aws_request_id="1"))
        assert resp["statusCode"] == 200 and json.loads(resp["body"]) == {"ok": True}
