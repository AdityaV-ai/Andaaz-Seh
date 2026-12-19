"""HTTP request and response bodies. Mirrored in frontend/src/api/types.ts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from andaaz.records import ErrorInfo, RecipeRecord, Source
from andaaz.schema import Confirmation, Recipe
from andaaz.service import Capabilities
from andaaz.status import Status


class ConfigView(BaseModel):
    voice: bool
    extractor: str
    max_upload_bytes: int
    max_audio_seconds: int
    accepted_audio_types: list[str]
    min_text_chars: int
    max_text_chars: int

    @classmethod
    def of(cls, caps: Capabilities) -> ConfigView:
        return cls(
            voice=caps.voice, extractor=caps.extractor, max_upload_bytes=caps.max_upload_bytes,
            max_audio_seconds=caps.max_audio_seconds, accepted_audio_types=list(caps.accepted_audio_types),
            min_text_chars=caps.min_text_chars, max_text_chars=caps.max_text_chars,
        )


class CreateAudioRecipe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["audio"]
    content_type: str = Field(min_length=3, max_length=100)
    size_bytes: int = Field(gt=0)


class CreateTextRecipe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["text"]
    text: str = Field(max_length=25_000)
    cook_name: str | None = Field(default=None, max_length=200)


class UploadView(BaseModel):
    url: str
    method: str
    headers: dict[str, str]
    expires_in: int


class RecipeView(BaseModel):
    recipe_id: str
    status: Status
    source: Source
    created_at: str
    updated_at: str
    expires_at: int
    stage_times: dict[str, str]
    title: str | None
    cook_name: str | None
    languages: list[str]
    transcript: str | None
    recipe: Recipe | None
    confirmations: dict[str, Confirmation]
    pending_confirmations: int
    error: ErrorInfo | None
    can_retry: bool

    @classmethod
    def of(cls, record: RecipeRecord, can_retry: bool) -> RecipeView:
        recipe = record.recipe
        pending = 0
        if recipe:
            pending = sum(1 for i in recipe.ingredients if i.needs_confirmation and i.id not in record.confirmations)
        return cls(
            recipe_id=record.recipe_id, status=record.status, source=record.source,
            created_at=record.created_at, updated_at=record.updated_at, expires_at=record.expires_at,
            stage_times=record.timings, title=record.title or (recipe.dish_name if recipe else None),
            cook_name=record.cook_name, languages=record.languages or (recipe.languages if recipe else []),
            transcript=record.transcript if record.status in (Status.READY, Status.FAILED) else None,
            recipe=recipe, confirmations=record.confirmations, pending_confirmations=pending,
            error=record.error, can_retry=can_retry,
        )


class RecipeSummary(BaseModel):
    recipe_id: str
    status: Status
    title: str | None
    created_at: str
    ingredient_count: int
    step_count: int
    pending_confirmations: int


class CreatedView(BaseModel):
    recipe: RecipeView
    upload: UploadView | None = None


class UpdateRecipe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmations: dict[str, Confirmation] | None = None
    clear_confirmations: list[str] | None = Field(default=None, max_length=200)
    title: str | None = Field(default=None, max_length=300)
    cook_name: str | None = Field(default=None, max_length=200)


class ApiError(BaseModel):
    code: str
    message: str
