"""The stored recipe record (one per recording or typed recipe)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum

from pydantic import BaseModel, Field
from ulid import ULID

from andaaz.schema import Confirmation, Recipe
from andaaz.status import Status

DRAFT_TTL = timedelta(days=7)


class Source(StrEnum):
    AUDIO = "audio"
    TEXT = "text"


class ErrorInfo(BaseModel):
    code: str
    message: str = Field(description="Readable, safe to show to the user.")


class RecipeRecord(BaseModel):
    recipe_id: str
    status: Status
    source: Source
    created_at: str
    updated_at: str
    expires_at: int = Field(description="Epoch seconds; DynamoDB TTL attribute.")
    audio_key: str | None = None
    audio_content_type: str | None = None
    transcript_key: str | None = None
    transcript: str | None = None
    languages: list[str] = Field(default_factory=list)
    recipe: Recipe | None = None
    confirmations: dict[str, Confirmation] = Field(default_factory=dict)
    title: str | None = Field(default=None, description="User-edited dish name; overrides recipe.dish_name.")
    cook_name: str | None = Field(default=None, description="'From the kitchen of …'.")
    error: ErrorInfo | None = None
    timings: dict[str, str] = Field(default_factory=dict, description="Status -> ISO time it was entered.")
    attempts: int = 0
    version: int = Field(default=0, description="Incremented on every write; used for optimistic locking.")
    # Reserved for Phase E (accounts); unused until then.
    owner_id: str | None = None
    visibility: str = "unlisted"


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
