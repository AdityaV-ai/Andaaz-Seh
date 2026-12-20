"""The stored recipe record (one per recording or typed recipe)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum

from pydantic import BaseModel, Field
from ulid import ULID

from andaaz.schema import Confirmation, Recipe
from andaaz.status import Status
from andaaz.video import VideoInfo

DRAFT_TTL = timedelta(days=7)


class Source(StrEnum):
    AUDIO = "audio"
    TEXT = "text"
    VIDEO = "video"


class Visibility(StrEnum):
    UNLISTED = "unlisted"  # anyone with the link
    PUBLIC = "public"      # also listed in the community feed


class ErrorInfo(BaseModel):
    code: str
    message: str = Field(description="Readable, safe to show to the user.")


class RecipeRecord(BaseModel):
    recipe_id: str
    status: Status
    source: Source
    created_at: str
    updated_at: str
    expires_at: int | None = Field(description="Epoch seconds; DynamoDB TTL attribute. None = kept (published recipes).")
    audio_key: str | None = None
    audio_content_type: str | None = None
    spoken_language: str = Field(default="auto", description="Language chosen for the recording (andaaz.languages code) or 'auto'.")
    transcript_key: str | None = None
    transcript: str | None = None
    live_transcript: str | None = Field(default=None, description="Words heard so far, while transcribing (where the transcriber streams).")
    languages: list[str] = Field(default_factory=list)
    video: VideoInfo | None = Field(default=None, description="The cooking video this recipe was read from.")
    recipe: Recipe | None = None
    confirmations: dict[str, Confirmation] = Field(default_factory=dict)
    title: str | None = Field(default=None, description="User-edited dish name; overrides recipe.dish_name.")
    cook_name: str | None = Field(default=None, description="'From the kitchen of …'.")
    error: ErrorInfo | None = None
    timings: dict[str, str] = Field(default_factory=dict, description="Status -> ISO time it was entered.")
    attempts: int = 0
    version: int = Field(default=0, description="Incremented on every write; used for optimistic locking.")
    # Community. owner_id is a lightweight author id (see andaaz.community) until real accounts arrive.
    owner_id: str | None = None
    visibility: Visibility = Visibility.UNLISTED
    published_at: str | None = None
    author_name: str | None = Field(default=None, description="Publisher's display name, captured at publish time.")
    share_transcript: bool = Field(default=False, description="Whether the public page shows the full transcript.")
    lovers: list[str] = Field(default_factory=list, description="Author ids who loved this recipe.")
    comment_count: int = 0


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def new_recipe_id() -> str:
    return str(ULID()).lower()


def new_record(source: Source, status: Status, **fields) -> RecipeRecord:
    created = datetime.now(UTC)
    stamp = now_iso()
    return RecipeRecord(
        recipe_id=new_recipe_id(),
        status=status,
        source=source,
        created_at=stamp,
        updated_at=stamp,
        expires_at=int((created + DRAFT_TTL).timestamp()),
        timings={status.value: stamp},
        **fields,
    )
