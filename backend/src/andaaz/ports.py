"""Interfaces between the pipeline and the outside world. Adapters live in andaaz.adapters."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from andaaz.community_models import Author, Comment
from andaaz.video import VideoContent, VideoInfo
from andaaz.records import RecipeRecord
from andaaz.schema import ExtractedRecipe
from andaaz.status import Status


class RecordNotFound(Exception):
    pass


class RecipeRepository(Protocol):
    def create(self, record: RecipeRecord) -> None: ...

    def get(self, recipe_id: str) -> RecipeRecord:
        """Raise RecordNotFound if missing or expired."""
        ...

    def get_many(self, recipe_ids: list[str]) -> list[RecipeRecord]: ...

    def transition(self, recipe_id: str, expected: Status, target: Status, **fields) -> bool:
        """Atomically move ``expected`` -> ``target`` and set fields. False if the status was not ``expected``."""
        ...

    def update(self, recipe_id: str, **fields) -> RecipeRecord:
        """Set non-status fields (confirmations, title, …). Raise RecordNotFound if missing."""
        ...

    def list_public(self, limit: int) -> list[RecipeRecord]:
        """Published recipes, newest first."""
        ...


class AuthorRepository(Protocol):
    def create(self, author: Author) -> None: ...

    def by_token_hash(self, token_hash: str) -> Author | None: ...

    def rename(self, token_hash: str, display_name: str) -> Author: ...


class CommentRepository(Protocol):
    def add(self, comment: Comment) -> None: ...

    def list_for_recipe(self, recipe_id: str, limit: int = 200) -> list[Comment]:
        """Oldest first."""
        ...

    def get(self, recipe_id: str, comment_id: str) -> Comment | None: ...

    def save(self, comment: Comment) -> None: ...


@dataclass(frozen=True)
class UploadTarget:
    url: str
    method: str
    headers: dict[str, str]
    expires_in: int


class BlobStorage(Protocol):
    def upload_target(self, key: str, content_type: str, size_bytes: int) -> UploadTarget: ...

    def exists(self, key: str) -> bool: ...

    def size(self, key: str) -> int: ...

    def read_bytes(self, key: str) -> bytes: ...

    def write_bytes(self, key: str, data: bytes, content_type: str) -> None: ...

    def uri(self, key: str) -> str:
        """Location understood by the transcriber (s3://… or a file path)."""
        ...


class JobState(StrEnum):
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class TranscriptionResult:
    state: JobState
    transcript: str | None = None
    languages: list[str] = field(default_factory=list)
    failure_reason: str | None = None
    translation: str | None = None  # English translation, for languages the offline reader can't read directly


class TranscriptionUnavailable(Exception):
    """The server has no transcriber configured."""


class Transcriber(Protocol):
    name: str
    #: App language codes (andaaz.languages) this engine can transcribe; "auto" is always allowed.
    languages: tuple[str, ...]

    def start(self, recipe_id: str, audio_key: str, content_type: str, language: str = "auto") -> None:
        """Start an asynchronous job in ``language`` (or auto-detect). Idempotent per recipe_id."""
        ...

    def result(self, recipe_id: str) -> TranscriptionResult:
        """Current state of the job; reads the transcript when completed."""
        ...

    def discard(self, recipe_id: str) -> None:
        """Forget a previous job so a retry can start a new one. No error if none exists."""
        ...


class Scheduler(Protocol):
    """Runs pipeline work outside the request: a thread locally, async Lambda/EventBridge on AWS."""

    def structure_later(self, recipe_id: str) -> None: ...

    def video_later(self, recipe_id: str) -> None:
        """Read a cooking video's captions and structure them, outside the request."""
        ...

    def watch_transcription(self, recipe_id: str) -> None:
        """Make sure transcription completion is noticed (polling locally; a no-op where EventBridge does it)."""
        ...


class VideoSource(Protocol):
    """Reads cooking videos (metadata, captions, description). Raises andaaz.video.VideoUnavailable."""

    name: str

    def lookup(self, video_id: str) -> VideoInfo: ...

    def read(self, video_id: str) -> VideoContent: ...


class ExtractionError(Exception):
    """The extractor could not produce a valid recipe. ``message`` is safe to show."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class Extractor(Protocol):
    name: str

    def extract(self, transcript: str) -> ExtractedRecipe: ...
