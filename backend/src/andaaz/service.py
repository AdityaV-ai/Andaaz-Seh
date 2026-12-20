"""The recipe pipeline: create, upload, transcribe, structure, confirm, retry.

Every stage either moves the recipe forward or ends it in FAILED with a readable reason. Work that changes
state first wins a status transition (a "claim"), so duplicate events never run a stage twice.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from andaaz import audio_formats, languages
from andaaz.adapters.transcribers import transcript_key
from andaaz.extraction.postprocess import finalize
from andaaz.ports import (
    BlobStorage,
    ExtractionError,
    Extractor,
    JobState,
    RecipeRepository,
    RecordNotFound,
    Scheduler,
    Transcriber,
    TranscriptionUnavailable,
    UploadTarget,
    VideoSource,
)
from andaaz.records import ErrorInfo, RecipeRecord, Source, new_record, now_iso
from andaaz.schema import Confirmation
from andaaz.status import Status
from andaaz.video import VideoInfo, VideoUnavailable, combined_text, parse_video_id, short_title

log = logging.getLogger("andaaz.pipeline")

MIN_TEXT_CHARS = 40
MAX_TEXT_CHARS = 20_000
MAX_ATTEMPTS = 3
# Failures caused by a service hiccup, where trying the same input again can succeed.
RETRYABLE = frozenset({
    "TRANSCRIBE_START_FAILED", "TRANSCRIBE_FAILED", "EXTRACTION_FAILED", "TIMED_OUT", "VOICE_UNAVAILABLE",
    "VIDEO_FETCH_FAILED", "VIDEO_UNAVAILABLE", "CAPTIONS_FAILED",
})
STALE_AFTER = {
    Status.UPLOADING: timedelta(minutes=30),
    Status.TRANSCRIBING: timedelta(minutes=20),
    Status.STRUCTURING: timedelta(minutes=6),
}
STALE_CODES = {
    # An upload that never arrived can't be retried: there is nothing to retry with.
    Status.UPLOADING: "UPLOAD_TIMED_OUT",
    Status.TRANSCRIBING: "TIMED_OUT",
    Status.STRUCTURING: "TIMED_OUT",
}
STALE_MESSAGES = {
    Status.UPLOADING: "The recording never finished uploading. Please try again.",
    Status.TRANSCRIBING: "Listening to the recording took too long. Please try again.",
    Status.STRUCTURING: "Writing the recipe took too long. Please try again.",
}


class InvalidRequest(Exception):
    """A client error; ``message`` is safe to show."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Capabilities:
    voice: bool
    extractor: str
    max_upload_bytes: int = audio_formats.MAX_UPLOAD_BYTES
    max_audio_seconds: int = audio_formats.MAX_AUDIO_SECONDS
    accepted_audio_types: tuple[str, ...] = tuple(audio_formats.AUDIO_TYPES)
    min_text_chars: int = MIN_TEXT_CHARS
    max_text_chars: int = MAX_TEXT_CHARS
    video: bool = False
    languages: tuple[str, ...] = ()


def audio_key_for(recipe_id: str, content_type: str) -> str:
    return f"audio/{recipe_id}.{audio_formats.extension(content_type)}"


def recipe_id_from_audio_key(key: str) -> str | None:
    if not key.startswith("audio/"):
        return None
    name = key[len("audio/"):]
    return name.split(".", 1)[0] or None


class RecipeService:
    def __init__(
        self,
        repo: RecipeRepository,
        storage: BlobStorage,
        transcriber: Transcriber,
        extractor: Extractor,
        scheduler: Scheduler,
        videos: VideoSource | None = None,
    ):
        self.repo = repo
        self.storage = storage
        self.transcriber = transcriber
        self.extractor = extractor
        self.scheduler = scheduler
        self.videos = videos

    # ---------- capabilities ----------

    def capabilities(self) -> Capabilities:
        return Capabilities(
            voice=self.transcriber.name != "none", extractor=self.extractor.name, video=self.videos is not None,
            languages=tuple(getattr(self.transcriber, "languages", ())),
        )

    # ---------- cooking videos ----------

    def _video_id(self, url: str) -> str:
        if self.videos is None:
            raise InvalidRequest("VIDEO_UNAVAILABLE", "Reading cooking videos isn't switched on for this server.")
        video_id = parse_video_id(url)
        if not video_id:
            raise InvalidRequest(
                "BAD_VIDEO_LINK", "That doesn't look like a YouTube link. Paste the address of the video, e.g. youtube.com/watch?v=…"
            )
        return video_id

    def preview_video(self, url: str) -> VideoInfo:
        """Look the video up so the person can confirm it's the right one before we read it."""
        video_id = self._video_id(url)
        try:
            return self.videos.lookup(video_id)
        except VideoUnavailable as exc:
            raise InvalidRequest(exc.code, exc.message) from exc

    def create_video(self, url: str, owner_id: str | None = None, text: str | None = None) -> RecipeRecord:
        info = self.preview_video(url)
        if text is not None:
            return self._create_video_from_text(info, text, owner_id)
        if not info.usable:
            raise InvalidRequest("VIDEO_NOT_USABLE", info.problem or "We can't make a recipe from this video.")
        record = new_record(
            Source.VIDEO, Status.TRANSCRIBING, video=info, owner_id=owner_id, attempts=1,
            title=short_title(info.title), cook_name=_clean(info.channel, 80),
        )
        self.repo.create(record)
        log.info("recipe created", extra={"recipe_id": record.recipe_id, "source": "video", "video_id": info.video_id})
        self.scheduler.video_later(record.recipe_id)
        return record

    def _create_video_from_text(self, info: VideoInfo, text: str, owner_id: str | None) -> RecipeRecord:
        """When we can't read the video ourselves, the person pastes its recipe (description or captions).

        The recipe still credits and links the video; the pasted text is the transcript every line is checked against.
        """
        if not info.can_paste:
            raise InvalidRequest("VIDEO_NOT_USABLE", info.problem or "We can't make a recipe from this video.")
        text = (text or "").strip()
        if len(text) < MIN_TEXT_CHARS:
            raise InvalidRequest("TEXT_TOO_SHORT", "Please paste a little more; include the ingredients and the steps.")
        if len(text) > MAX_TEXT_CHARS:
            raise InvalidRequest("TEXT_TOO_LONG", "That's longer than one recipe. Please keep it under 20,000 characters.")
        info = info.model_copy(update={"caption_language": None, "caption_kind": None, "usable": True, "problem": None})
        record = new_record(
            Source.VIDEO, Status.STRUCTURING, video=info, owner_id=owner_id, attempts=1,
            title=short_title(info.title), cook_name=_clean(info.channel, 80),
            transcript="Pasted from the video:\n" + text,
        )
        self.repo.create(record)
        log.info("recipe created", extra={"recipe_id": record.recipe_id, "source": "video-pasted", "video_id": info.video_id})
        self.scheduler.structure_later(record.recipe_id)
        return record

    def process_video(self, recipe_id: str) -> None:
        """Read the video's captions and description, then structure them like any transcript."""
        record = self.repo.get(recipe_id)
        if record.status != Status.TRANSCRIBING or record.video is None or self.videos is None:
            return
        try:
            content = self.videos.read(record.video.video_id)
        except VideoUnavailable as exc:
            self._fail(recipe_id, Status.TRANSCRIBING, exc.code, exc.message)
            return
        except Exception:
            log.exception("video read crashed", extra={"recipe_id": recipe_id})
            self._fail(recipe_id, Status.TRANSCRIBING, "VIDEO_FETCH_FAILED",
                       "We couldn't read the video just now. Please try again in a moment.")
            return
        text = combined_text(content)
        if len(text.strip()) < MIN_TEXT_CHARS:
            self._fail(recipe_id, Status.TRANSCRIBING, "NOTHING_TO_READ",
                       "The video's captions and description don't say enough about the recipe.")
            return
        languages = [content.info.caption_language] if content.info.caption_language else []
        if self.repo.transition(
            recipe_id, Status.TRANSCRIBING, Status.STRUCTURING,
            transcript=text[:MAX_TEXT_CHARS * 2], languages=languages, video=content.info,
        ):
            log.info("video read", extra={"recipe_id": recipe_id, "chars": len(text)})
            self.structure(recipe_id)

    # ---------- creation ----------

    def create_audio(
        self, content_type: str, size_bytes: int, owner_id: str | None = None, language: str = "auto"
    ) -> tuple[RecipeRecord, UploadTarget]:
        if self.transcriber.name == "none":
            raise InvalidRequest(
                "VOICE_UNAVAILABLE",
                "Voice recipes aren't switched on for this server yet. You can write the recipe out instead.",
            )
        if not audio_formats.is_supported(content_type):
            raise InvalidRequest("UNSUPPORTED_AUDIO", "That audio format isn't supported. Try MP3, WAV, M4A or WebM.")
        if size_bytes <= 0:
            raise InvalidRequest("EMPTY_AUDIO", "The recording is empty.")
        if size_bytes > audio_formats.MAX_UPLOAD_BYTES:
            raise InvalidRequest("AUDIO_TOO_LARGE", "Recordings can be up to 25 MB (about 5 minutes).")

        spoken = languages.normalize(language)
        if spoken != languages.AUTO and spoken not in self.transcriber.languages:
            raise InvalidRequest("LANGUAGE_UNSUPPORTED", "This server can't transcribe that language yet. Choose another, or Auto.")
        record = new_record(
            Source.AUDIO, Status.UPLOADING, audio_content_type=audio_formats.base_type(content_type),
            owner_id=owner_id, spoken_language=spoken,
        )
        record = record.model_copy(update={"audio_key": audio_key_for(record.recipe_id, content_type)})
        self.repo.create(record)
        target = self.storage.upload_target(record.audio_key, content_type, size_bytes)
        log.info("recipe created", extra={"recipe_id": record.recipe_id, "source": "audio", "bytes": size_bytes})
        return record, target

    def create_text(self, text: str, cook_name: str | None = None, owner_id: str | None = None) -> RecipeRecord:
        text = (text or "").strip()
        if len(text) < MIN_TEXT_CHARS:
            raise InvalidRequest("TEXT_TOO_SHORT", "Please write a little more; include the ingredients and the steps.")
        if len(text) > MAX_TEXT_CHARS:
            raise InvalidRequest("TEXT_TOO_LONG", "That's longer than one recipe. Please keep it under 20,000 characters.")
        record = new_record(
            Source.TEXT, Status.STRUCTURING, transcript=text, cook_name=_clean(cook_name, 80), attempts=1, owner_id=owner_id,
        )
        self.repo.create(record)
        log.info("recipe created", extra={"recipe_id": record.recipe_id, "source": "text"})
        self.scheduler.structure_later(record.recipe_id)
        return record

    # ---------- pipeline stages ----------

    def on_audio_uploaded(self, audio_key: str) -> None:
        recipe_id = recipe_id_from_audio_key(audio_key)
        if not recipe_id:
            log.warning("ignoring upload with unexpected key")
            return
        record = self.repo.get(recipe_id)
        if record.status != Status.UPLOADING:
            log.info("upload event ignored; already past UPLOADING", extra={"recipe_id": recipe_id})
            return
        if record.audio_key != audio_key:
            log.warning("upload key mismatch", extra={"recipe_id": recipe_id})
            return
        self._start_transcription(record, expected=Status.UPLOADING)

    def _start_transcription(self, record: RecipeRecord, expected: Status) -> None:
        rid = record.recipe_id
        size = self.storage.size(record.audio_key)
        if size > audio_formats.MAX_UPLOAD_BYTES:
            message = "Recordings can be up to 25 MB (about 5 minutes)."
            if expected == Status.FAILED:  # a retry: it is already FAILED, so just refuse
                raise InvalidRequest("AUDIO_TOO_LARGE", message)
            self._fail(rid, expected, "AUDIO_TOO_LARGE", message)
            return
        if not self.repo.transition(
            rid, expected, Status.TRANSCRIBING,
            transcript_key=transcript_key(rid), attempts=record.attempts + 1, error=None,
        ):
            return  # another worker claimed it
        try:
            self.transcriber.start(rid, record.audio_key, record.audio_content_type or "audio/webm", record.spoken_language)
        except TranscriptionUnavailable:
            self._fail(rid, Status.TRANSCRIBING, "VOICE_UNAVAILABLE", "Voice recipes aren't switched on for this server yet.")
            return
        except Exception:
            log.exception("could not start transcription", extra={"recipe_id": rid})
            self._fail(rid, Status.TRANSCRIBING, "TRANSCRIBE_START_FAILED", "We couldn't start listening to the recording. Please try again.")
            return
        log.info("transcription started", extra={"recipe_id": rid})
        self.scheduler.watch_transcription(rid)

    def record_partial_transcript(self, recipe_id: str, text: str) -> None:
        """Save the words heard so far, so the UI can show them appearing live."""
        try:
            record = self.repo.get(recipe_id)
        except RecordNotFound:
            return
        if record.status == Status.TRANSCRIBING:
            self.repo.update(recipe_id, live_transcript=text[:20_000])

    def on_transcription_finished(self, recipe_id: str) -> bool:
        """Check the transcription job. Returns True when the job is over (success or failure)."""
        record = self.repo.get(recipe_id)
        if record.status != Status.TRANSCRIBING:
            return True
        try:
            result = self.transcriber.result(recipe_id)
        except Exception:
            log.exception("could not read transcription result", extra={"recipe_id": recipe_id})
            self._fail(recipe_id, Status.TRANSCRIBING, "TRANSCRIBE_FAILED", "We couldn't read the transcription. Please try again.")
            return True
        if result.state == JobState.RUNNING:
            return False
        if result.state == JobState.FAILED:
            log.warning("transcription failed", extra={"recipe_id": recipe_id, "reason": (result.failure_reason or "")[:200]})
            self._fail(recipe_id, Status.TRANSCRIBING, "TRANSCRIBE_FAILED",
                       "We couldn't understand the audio. Try recording closer to the speaker, with less background noise.")
            return True
        transcript = (result.transcript or "").strip()
        if transcript and result.translation:
            # Kept side by side: the cook's own words stay the record; the translation helps the reader.
            transcript = f"{transcript}\n\n{languages.TRANSLATION_HEADER}\n{result.translation.strip()}"
        if len(transcript) < 10:
            self._fail(recipe_id, Status.TRANSCRIBING, "NO_SPEECH",
                       "We couldn't hear any words in the recording. Please check the microphone and try again.")
            return True
        if self.repo.transition(
            recipe_id, Status.TRANSCRIBING, Status.STRUCTURING,
            transcript=transcript, languages=result.languages, live_transcript=None,
        ):
            log.info("transcription done", extra={"recipe_id": recipe_id, "chars": len(transcript)})
            self.structure(recipe_id)
        return True

    def structure(self, recipe_id: str) -> None:
        """Run the extractor. Only the worker that moved the recipe into STRUCTURING may call this."""
        record = self.repo.get(recipe_id)
        if record.status != Status.STRUCTURING:
            return
        try:
            extracted = self.extractor.extract(record.transcript or "")
            recipe = finalize(extracted, record.transcript or "", record.languages, self.extractor.name)
        except ExtractionError as exc:
            log.warning("extraction failed", extra={"recipe_id": recipe_id, "code": exc.code})
            self._fail(recipe_id, Status.STRUCTURING, exc.code, exc.message)
            return
        except Exception:
            log.exception("extraction crashed", extra={"recipe_id": recipe_id})
            self._fail(recipe_id, Status.STRUCTURING, "EXTRACTION_FAILED",
                       "We couldn't turn this into a recipe. Please try again in a moment.")
            return
        if not recipe.ingredients and not recipe.steps:
            self._fail(recipe_id, Status.STRUCTURING, "NOT_A_RECIPE",
                       "We couldn't find any ingredients or steps. Make sure it describes how to cook the dish: "
                       "what goes in, and what to do with it.")
            return
        self.repo.transition(recipe_id, Status.STRUCTURING, Status.READY, recipe=recipe, error=None)
        log.info("recipe ready", extra={
            "recipe_id": recipe_id, "ingredients": len(recipe.ingredients), "steps": len(recipe.steps),
            "to_confirm": sum(i.needs_confirmation for i in recipe.ingredients),
        })

    def _fail(self, recipe_id: str, expected: Status, code: str, message: str) -> None:
        self.repo.transition(recipe_id, expected, Status.FAILED, error=ErrorInfo(code=code, message=message))

    # ---------- reads ----------

    def get(self, recipe_id: str) -> RecipeRecord:
        record = self.repo.get(recipe_id)
        return self._expire_if_stale(record)

    def get_many(self, recipe_ids: list[str]) -> list[RecipeRecord]:
        return [self._expire_if_stale(r) for r in self.repo.get_many(recipe_ids)]

    def _expire_if_stale(self, record: RecipeRecord) -> RecipeRecord:
        limit = STALE_AFTER.get(record.status)
        if not limit:
            return record
        entered = record.timings.get(record.status.value) or record.updated_at
        started = datetime.fromisoformat(entered.replace("Z", "+00:00"))
        if datetime.now(UTC) - started < limit:
            return record
        log.warning("recipe stuck; marking failed", extra={"recipe_id": record.recipe_id, "status": record.status.value})
        self._fail(record.recipe_id, record.status, STALE_CODES[record.status], STALE_MESSAGES[record.status])
        return self.repo.get(record.recipe_id)

    # ---------- user edits ----------

    def update(
        self,
        recipe_id: str,
        confirmations: dict[str, Confirmation] | None = None,
        title: str | None = None,
        cook_name: str | None = None,
        clear: list[str] | None = None,
    ) -> RecipeRecord:
        record = self.repo.get(recipe_id)
        fields: dict = {}
        if confirmations is not None or clear:
            if record.status != Status.READY or record.recipe is None:
                raise InvalidRequest("NOT_READY", "Amounts can be confirmed once the recipe is ready.")
            known = {i.id for i in record.recipe.ingredients}
            unknown = (set(confirmations or {}) | set(clear or [])) - known
            if unknown:
                raise InvalidRequest("UNKNOWN_INGREDIENT", "Some ingredients in the request don't exist in this recipe.")
            merged = dict(record.confirmations)
            stamp = now_iso()
            for ing_id, conf in (confirmations or {}).items():
                if conf.text is None and conf.approx is None:
                    raise InvalidRequest("EMPTY_CONFIRMATION", "Please give an amount, or keep the suggested one.")
                merged[ing_id] = conf.model_copy(update={"confirmed_at": stamp})
            for ing_id in clear or []:
                merged.pop(ing_id, None)
            fields["confirmations"] = merged
        if title is not None:
            fields["title"] = _clean(title, 160)
        if cook_name is not None:
            fields["cook_name"] = _clean(cook_name, 80)
        if not fields:
            return record
        return self.repo.update(recipe_id, **fields)

    def can_retry(self, record: RecipeRecord) -> bool:
        if record.status != Status.FAILED or record.attempts >= MAX_ATTEMPTS:
            return False
        if record.error and record.error.code not in RETRYABLE:
            return False  # the same input would fail the same way
        if record.transcript:
            return True
        if record.video:
            return self.videos is not None
        return bool(record.audio_key) and self.transcriber.name != "none"

    def retry(self, recipe_id: str) -> RecipeRecord:
        record = self.repo.get(recipe_id)
        if record.status != Status.FAILED:
            raise InvalidRequest("NOT_FAILED", "Only a failed recipe can be retried.")
        if record.attempts >= MAX_ATTEMPTS:
            raise InvalidRequest("TOO_MANY_ATTEMPTS", "This recipe has been retried too many times. Please start a new one.")
        if record.error and record.error.code not in RETRYABLE:
            raise InvalidRequest("NOT_RETRYABLE", "Trying again would give the same result. Please record or write it again.")
        if record.transcript:
            if self.repo.transition(recipe_id, Status.FAILED, Status.STRUCTURING, error=None, attempts=record.attempts + 1):
                self.scheduler.structure_later(recipe_id)
        elif record.video:
            if self.videos is None:
                raise InvalidRequest("VIDEO_UNAVAILABLE", "Reading cooking videos isn't switched on for this server.")
            if self.repo.transition(recipe_id, Status.FAILED, Status.TRANSCRIBING, error=None, attempts=record.attempts + 1):
                self.scheduler.video_later(recipe_id)
        elif record.audio_key and self.storage.exists(record.audio_key):
            if self.transcriber.name == "none":
                raise InvalidRequest("VOICE_UNAVAILABLE", "Voice recipes aren't switched on for this server yet.")
            self.transcriber.discard(recipe_id)
            self._start_transcription(record, expected=Status.FAILED)
        else:
            raise InvalidRequest("NOTHING_TO_RETRY", "The recording is no longer available. Please record it again.")
        return self.repo.get(recipe_id)


def _clean(value: str | None, limit: int) -> str | None:
    if value is None:
        return None
    value = " ".join(value.split())[:limit]
    return value or None
