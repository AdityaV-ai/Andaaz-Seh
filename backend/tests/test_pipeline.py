from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from conftest import FakeTranscriber, ManualScheduler, make_service

from andaaz.ports import ExtractionError, JobState, TranscriptionResult
from andaaz.records import now_iso
from andaaz.schema import ApproxRange, Confirmation
from andaaz.service import InvalidRequest, recipe_id_from_audio_key
from andaaz.status import Status

TEXT = "Kadhai mein do chammach tel garam karo. Phir jeera daalo aur jab jeera chatakne lage tab pyaaz daal do."


def upload(service, content_type="audio/webm;codecs=opus", data=b"fake-audio"):
    record, target = service.create_audio(content_type, len(data))
    service.storage.write_bytes(record.audio_key, data, content_type)
    return record, target


class BrokenExtractor:
    name = "broken"

    def __init__(self, exc):
        self.exc = exc

    def extract(self, transcript):
        raise self.exc


class TestAudioFlow:
    def test_happy_path(self, tmp_path):
        t = FakeTranscriber()
        service = make_service(tmp_path, transcriber=t)
        record, target = upload(service)
        assert record.status == Status.UPLOADING and record.audio_key.endswith(".webm")
        assert target.method == "PUT" and "sig=" in target.url
        service.on_audio_uploaded(record.audio_key)
        done = service.get(record.recipe_id)
        assert done.status == Status.READY
        assert done.languages == ["hi-IN", "en-IN"]
        assert set(done.timings) == {"UPLOADING", "TRANSCRIBING", "STRUCTURING", "READY"}
        assert done.recipe.ingredients and t.started == [record.recipe_id]

    def test_duplicate_upload_events_start_one_job(self, tmp_path):
        t = FakeTranscriber()
        sched = ManualScheduler()
        service = make_service(tmp_path, transcriber=t, scheduler=sched)
        record, _ = upload(service)
        service.on_audio_uploaded(record.audio_key)
        service.on_audio_uploaded(record.audio_key)
        assert t.started == [record.recipe_id]
        assert service.get(record.recipe_id).status == Status.TRANSCRIBING

    def test_duplicate_completion_events_structure_once(self, tmp_path):
        calls = []

        class CountingExtractor:
            name = "counting"

            def extract(self, transcript):
                from andaaz.extraction.offline_extractor import OfflineExtractor
                calls.append(1)
                return OfflineExtractor().extract(transcript)

        service = make_service(tmp_path, extractor=CountingExtractor(), scheduler=ManualScheduler())
        record, _ = upload(service)
        service.on_audio_uploaded(record.audio_key)
        assert service.on_transcription_finished(record.recipe_id)
        assert service.on_transcription_finished(record.recipe_id)
        assert len(calls) == 1 and service.get(record.recipe_id).status == Status.READY

    def test_running_job_keeps_waiting(self, tmp_path):
        t = FakeTranscriber(default=TranscriptionResult(state=JobState.RUNNING))
        service = make_service(tmp_path, transcriber=t, scheduler=ManualScheduler())
        record, _ = upload(service)
        service.on_audio_uploaded(record.audio_key)
        assert service.on_transcription_finished(record.recipe_id) is False
        assert service.get(record.recipe_id).status == Status.TRANSCRIBING

    @pytest.mark.parametrize("result,code", [
        (TranscriptionResult(state=JobState.FAILED, failure_reason="bad media"), "TRANSCRIBE_FAILED"),
        (TranscriptionResult(state=JobState.COMPLETED, transcript="  "), "NO_SPEECH"),
    ])
    def test_transcription_failures_end_in_failed(self, tmp_path, result, code):
        service = make_service(tmp_path, transcriber=FakeTranscriber(default=result))
        record, _ = upload(service)
        service.on_audio_uploaded(record.audio_key)
        got = service.get(record.recipe_id)
        assert got.status == Status.FAILED and got.error.code == code and got.error.message

    def test_start_failure_ends_in_failed(self, tmp_path):
        service = make_service(tmp_path, transcriber=FakeTranscriber(fail_start=True))
        record, _ = upload(service)
        service.on_audio_uploaded(record.audio_key)
        assert service.get(record.recipe_id).error.code == "TRANSCRIBE_START_FAILED"

    def test_oversized_object_rejected_after_upload(self, tmp_path, monkeypatch):
        service = make_service(tmp_path)
        record, _ = upload(service)
        monkeypatch.setattr(service.storage, "size", lambda key: 26 * 1024 * 1024)
        service.on_audio_uploaded(record.audio_key)
        assert service.get(record.recipe_id).error.code == "AUDIO_TOO_LARGE"

    @pytest.mark.parametrize("ctype,size,code", [
        ("video/avi", 10, "UNSUPPORTED_AUDIO"), ("audio/mpeg", 0, "EMPTY_AUDIO"),
        ("audio/mpeg", 30 * 1024 * 1024, "AUDIO_TOO_LARGE"),
    ])
    def test_create_audio_validation(self, service, ctype, size, code):
        with pytest.raises(InvalidRequest) as e:
            service.create_audio(ctype, size)
        assert e.value.code == code

    def test_voice_unavailable_without_transcriber(self, tmp_path):
        from andaaz.adapters.transcribers import NoTranscriber
        service = make_service(tmp_path, transcriber=NoTranscriber())
        assert service.capabilities().voice is False
        with pytest.raises(InvalidRequest) as e:
            service.create_audio("audio/webm", 10)
        assert e.value.code == "VOICE_UNAVAILABLE"

    def test_unrelated_keys_ignored(self, service):
        service.on_audio_uploaded("transcripts/x.json")
        assert recipe_id_from_audio_key("audio/abc.webm") == "abc"
        assert recipe_id_from_audio_key("other/abc.webm") is None


class TestTextFlow:
    def test_text_goes_straight_to_structuring(self, service):
        record = service.create_text(TEXT, cook_name="  Dadi   ji ")
        got = service.get(record.recipe_id)
        assert got.status == Status.READY and got.cook_name == "Dadi ji"
        assert "UPLOADING" not in got.timings

    @pytest.mark.parametrize("text,code", [("too short", "TEXT_TOO_SHORT"), ("x" * 20_001, "TEXT_TOO_LONG")])
    def test_text_validation(self, service, text, code):
        with pytest.raises(InvalidRequest) as e:
            service.create_text(text)
        assert e.value.code == code

    def test_not_a_recipe_fails_readably(self, service):
        record = service.create_text("This is a message about the weather, which has been lovely all week long.")
        got = service.get(record.recipe_id)
        assert got.status == Status.FAILED and got.error.code == "NOT_A_RECIPE"

    @pytest.mark.parametrize("exc,code", [
        (ExtractionError("EXTRACTION_FAILED", "nope"), "EXTRACTION_FAILED"),
        (RuntimeError("crash"), "EXTRACTION_FAILED"),
    ])
    def test_extractor_errors_fail_readably(self, tmp_path, exc, code):
        service = make_service(tmp_path, extractor=BrokenExtractor(exc))
        got = service.get(service.create_text(TEXT).recipe_id)
        assert got.status == Status.FAILED and got.error.code == code


class TestConfirmations:
    def ready(self, service):
        return service.get(service.create_text(TEXT).recipe_id)

    def test_confirm_and_clear(self, service):
        rec = self.ready(service)
        oil = next(i for i in rec.recipe.ingredients if i.name == "Oil")
        conf = Confirmation(text="2 tbsp", approx=ApproxRange(min=2, max=2, unit="tbsp"))
        updated = service.update(rec.recipe_id, confirmations={oil.id: conf})
        assert updated.confirmations[oil.id].confirmed_at
        assert updated.recipe == rec.recipe, "model output is never overwritten by confirmations"
        cleared = service.update(rec.recipe_id, clear=[oil.id])
        assert oil.id not in cleared.confirmations

    def test_unknown_ingredient_rejected(self, service):
        rec = self.ready(service)
        with pytest.raises(InvalidRequest) as e:
            service.update(rec.recipe_id, confirmations={"i99": Confirmation(text="1")})
        assert e.value.code == "UNKNOWN_INGREDIENT"

    def test_empty_confirmation_rejected(self, service):
        rec = self.ready(service)
        with pytest.raises(InvalidRequest):
            service.update(rec.recipe_id, confirmations={"i1": Confirmation()})

    def test_cannot_confirm_before_ready(self, tmp_path):
        service = make_service(tmp_path, scheduler=ManualScheduler())
        rec = service.create_text(TEXT)
        with pytest.raises(InvalidRequest) as e:
            service.update(rec.recipe_id, confirmations={"i1": Confirmation(text="1")})
        assert e.value.code == "NOT_READY"

    def test_title_and_cook_name(self, service):
        rec = self.ready(service)
        updated = service.update(rec.recipe_id, title="  Maa ki   dal ", cook_name="")
        assert updated.title == "Maa ki dal" and updated.cook_name is None


class TestRetryAndStale:
    def test_retry_text_after_extraction_failure(self, tmp_path):
        flaky = BrokenExtractor(ExtractionError("EXTRACTION_FAILED", "nope"))
        service = make_service(tmp_path, extractor=flaky)
        rec = service.create_text(TEXT)
        assert service.can_retry(service.get(rec.recipe_id))
        from andaaz.extraction.offline_extractor import OfflineExtractor
        service.extractor = OfflineExtractor()
        assert service.retry(rec.recipe_id).status == Status.READY

    def test_retry_audio_restarts_transcription(self, tmp_path):
        t = FakeTranscriber(default=TranscriptionResult(state=JobState.FAILED, failure_reason="x"))
        service = make_service(tmp_path, transcriber=t)
        rec, _ = upload(service)
        service.on_audio_uploaded(rec.audio_key)
        t.default = TranscriptionResult(state=JobState.COMPLETED, transcript=TEXT, languages=["hi-IN"])
        after = service.retry(rec.recipe_id)
        assert after.status == Status.READY and after.error is None
        assert t.discarded == [rec.recipe_id] and len(t.started) == 2

    def test_retry_limits(self, tmp_path):
        service = make_service(tmp_path, extractor=BrokenExtractor(RuntimeError()))
        rec = service.create_text(TEXT)
        service.retry(rec.recipe_id)
        service.retry(rec.recipe_id)
        with pytest.raises(InvalidRequest) as e:
            service.retry(rec.recipe_id)
        assert e.value.code == "TOO_MANY_ATTEMPTS"
        assert not service.can_retry(service.get(rec.recipe_id))

    def test_deterministic_failures_are_not_retryable(self, service):
        # Regression (round 001 bug-fix pass): "Try again" was offered for NOT_A_RECIPE, which can only fail again.
        rec = service.create_text("This is a message about the weather, which has been lovely all week long.")
        failed = service.get(rec.recipe_id)
        assert failed.error.code == "NOT_A_RECIPE" and not service.can_retry(failed)
        with pytest.raises(InvalidRequest) as e:
            service.retry(rec.recipe_id)
        assert e.value.code == "NOT_RETRYABLE"

    def test_upload_that_never_arrived_is_not_retryable(self, tmp_path):
        # Regression (round 001 review): UPLOADING timeouts offered "Try again", which could only fail.
        service = make_service(tmp_path)
        rec, _ = service.create_audio("audio/webm", 10)
        old = (datetime.now(UTC) - timedelta(minutes=40)).isoformat().replace("+00:00", "Z")
        service.repo.update(rec.recipe_id, timings={"UPLOADING": old})
        got = service.get(rec.recipe_id)
        assert got.error.code == "UPLOAD_TIMED_OUT" and not service.can_retry(got)

    def test_oversized_audio_on_retry_is_refused_not_crashed(self, tmp_path, monkeypatch):
        # Regression (round 001 review): retry hit FAILED->FAILED and raised InvalidTransition (500).
        t = FakeTranscriber(default=TranscriptionResult(state=JobState.FAILED, failure_reason="x"))
        service = make_service(tmp_path, transcriber=t)
        rec, _ = upload(service)
        service.on_audio_uploaded(rec.audio_key)
        monkeypatch.setattr(service.storage, "size", lambda key: 30 * 1024 * 1024)
        with pytest.raises(InvalidRequest) as e:
            service.retry(rec.recipe_id)
        assert e.value.code == "AUDIO_TOO_LARGE"

    def test_ready_recipe_cannot_be_retried(self, service):
        rec = service.create_text(TEXT)
        with pytest.raises(InvalidRequest) as e:
            service.retry(rec.recipe_id)
        assert e.value.code == "NOT_FAILED"

    def test_stuck_recipe_is_failed_on_read(self, tmp_path):
        service = make_service(tmp_path, scheduler=ManualScheduler())
        rec = service.create_text(TEXT)
        old = (datetime.now(UTC) - timedelta(minutes=10)).isoformat().replace("+00:00", "Z")
        service.repo.update(rec.recipe_id, timings={"STRUCTURING": old})
        got = service.get(rec.recipe_id)
        assert got.status == Status.FAILED and got.error.code == "TIMED_OUT"
        assert now_iso()  # sanity
