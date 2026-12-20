"""Transcriber adapters: Amazon Transcribe, and a 'none' adapter for servers without speech-to-text."""

from __future__ import annotations

from typing import Any

from botocore.exceptions import ClientError

from andaaz.audio_formats import media_format
from andaaz.languages import BY_CODE, LANGUAGES, normalize
from andaaz.ports import JobState, TranscriptionResult, TranscriptionUnavailable
from andaaz.transcript import TranscriptParseError, parse_transcribe_output

JOB_PREFIX = "andaaz-"


def job_name(recipe_id: str) -> str:
    return f"{JOB_PREFIX}{recipe_id}"


def recipe_id_from_job(name: str) -> str | None:
    return name[len(JOB_PREFIX):] if name.startswith(JOB_PREFIX) else None


def transcript_key(recipe_id: str) -> str:
    return f"transcripts/{recipe_id}.json"


class NoTranscriber:
    """Used when no speech-to-text service is configured (e.g. local development without AWS)."""

    name = "none"
    languages: tuple[str, ...] = ()

    def start(self, recipe_id: str, audio_key: str, content_type: str, language: str = "auto") -> None:
        raise TranscriptionUnavailable()

    def result(self, recipe_id: str) -> TranscriptionResult:
        raise TranscriptionUnavailable()

    def discard(self, recipe_id: str) -> None:
        return None


class AwsTranscriber:
    name = "aws-transcribe"

    def __init__(self, client: Any, storage: Any, language_options: list[str]):
        """``storage`` must be the S3 blob storage holding the audio; transcripts are written to the same bucket."""
        self._client = client
        self._storage = storage
        self._languages = language_options
        self.languages = tuple(l.code for l in LANGUAGES if l.transcribe)

    def _language_params(self, language: str) -> dict[str, Any]:
        """Auto: the configured options (default en-IN + hi-IN). A chosen language is paired with Indian English,
        because home cooks mix English words into every Indian language."""
        lang = BY_CODE.get(normalize(language))
        if lang and lang.transcribe:
            options = [lang.transcribe] if lang.code == "en" else [lang.transcribe, "en-IN"]
        else:
            options = list(self._languages)
        if len(options) > 1:
            return {"IdentifyMultipleLanguages": True, "LanguageOptions": options}
        return {"LanguageCode": options[0]}

    def start(self, recipe_id: str, audio_key: str, content_type: str, language: str = "auto") -> None:
        params: dict[str, Any] = {
            "TranscriptionJobName": job_name(recipe_id),
            "Media": {"MediaFileUri": self._storage.uri(audio_key)},
            "MediaFormat": media_format(content_type),
            "OutputBucketName": self._storage.bucket,
            "OutputKey": transcript_key(recipe_id),
            **self._language_params(language),
        }
        try:
            self._client.start_transcription_job(**params)
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConflictException":
                return  # job already exists: a retried event; nothing to do
            raise

    def discard(self, recipe_id: str) -> None:
        try:
            self._client.delete_transcription_job(TranscriptionJobName=job_name(recipe_id))
        except ClientError as exc:
            if exc.response["Error"]["Code"] not in ("BadRequestException", "NotFoundException"):
                raise

    def result(self, recipe_id: str) -> TranscriptionResult:
        job = self._client.get_transcription_job(TranscriptionJobName=job_name(recipe_id))["TranscriptionJob"]
        status = job["TranscriptionJobStatus"]
        if status in ("QUEUED", "IN_PROGRESS"):
            return TranscriptionResult(state=JobState.RUNNING)
        if status == "FAILED":
            return TranscriptionResult(state=JobState.FAILED, failure_reason=job.get("FailureReason", "unknown"))
        try:
            text, languages = parse_transcribe_output(self._storage.read_bytes(transcript_key(recipe_id)))
        except TranscriptParseError as exc:
            return TranscriptionResult(state=JobState.FAILED, failure_reason=str(exc))
        return TranscriptionResult(state=JobState.COMPLETED, transcript=text, languages=languages)
