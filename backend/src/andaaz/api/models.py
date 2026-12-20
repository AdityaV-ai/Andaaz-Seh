"""HTTP request and response bodies. Mirrored in frontend/src/api/types.ts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from andaaz.community import can_edit, is_owner
from andaaz.community_models import Author
from andaaz.languages import LANGUAGES
from andaaz.records import ErrorInfo, RecipeRecord, Source, Visibility
from andaaz.schema import Confirmation, Recipe
from andaaz.service import Capabilities
from andaaz.status import Status
from andaaz.video import VideoInfo


class LanguageOption(BaseModel):
    code: str
    name: str
    native: str


class ConfigView(BaseModel):
    voice: bool
    extractor: str
    max_upload_bytes: int
    max_audio_seconds: int
    accepted_audio_types: list[str]
    min_text_chars: int
    max_text_chars: int
    video: bool
    languages: list[LanguageOption] = Field(description="Languages recordings can be in (besides auto-detect).")

    @classmethod
    def of(cls, caps: Capabilities) -> ConfigView:
        return cls(
            voice=caps.voice, extractor=caps.extractor, max_upload_bytes=caps.max_upload_bytes,
            max_audio_seconds=caps.max_audio_seconds, accepted_audio_types=list(caps.accepted_audio_types),
            min_text_chars=caps.min_text_chars, max_text_chars=caps.max_text_chars, video=caps.video,
            languages=[LanguageOption(code=l.code, name=l.name, native=l.native) for l in LANGUAGES if l.code in caps.languages],
        )


class CreateAudioRecipe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["audio"]
    content_type: str = Field(min_length=3, max_length=100)
    size_bytes: int = Field(gt=0)
    language: str = Field(default="auto", max_length=10, description="Spoken language code, or 'auto'.")


class CreateVideoRecipe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["video"]
    url: str = Field(min_length=5, max_length=500)
    text: str | None = Field(default=None, max_length=25_000, description="Recipe text pasted from the video, when we can't read it.")


class VideoLookup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=5, max_length=500)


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
    expires_at: int | None
    stage_times: dict[str, str]
    title: str | None
    cook_name: str | None
    languages: list[str]
    transcript: str | None
    video: VideoInfo | None
    recipe: Recipe | None
    confirmations: dict[str, Confirmation]
    pending_confirmations: int
    error: ErrorInfo | None
    can_retry: bool
    # community
    visibility: Visibility
    published_at: str | None
    author_name: str | None
    share_transcript: bool
    love_count: int
    loved_by_me: bool
    comment_count: int
    is_owner: bool
    can_edit: bool

    @classmethod
    def of(cls, record: RecipeRecord, can_retry: bool, viewer: Author | None = None) -> RecipeView:
        recipe = record.recipe
        pending = 0
        if recipe:
            pending = sum(1 for i in recipe.ingredients if i.needs_confirmation and i.id not in record.confirmations)
        owner = is_owner(record, viewer)
        # A shared recipe shows its transcript to others only if the sharer chose to.
        transcript = record.transcript or record.live_transcript  # live words while transcribing, then the full text
        if record.owner_id and not owner and not record.share_transcript:
            transcript = None
        return cls(
            recipe_id=record.recipe_id, status=record.status, source=record.source,
            created_at=record.created_at, updated_at=record.updated_at, expires_at=record.expires_at,
            stage_times=record.timings, title=record.title or (recipe.dish_name if recipe else None),
            cook_name=record.cook_name, languages=record.languages or (recipe.languages if recipe else []),
            transcript=transcript, video=record.video,
            recipe=recipe, confirmations=record.confirmations, pending_confirmations=pending,
            error=record.error, can_retry=can_retry and can_edit(record, viewer),
            visibility=record.visibility, published_at=record.published_at, author_name=record.author_name,
            share_transcript=record.share_transcript, love_count=len(record.lovers),
            loved_by_me=bool(viewer and viewer.author_id in record.lovers), comment_count=record.comment_count,
            is_owner=owner, can_edit=can_edit(record, viewer),
        )


class AuthorView(BaseModel):
    author_id: str
    display_name: str


class CreatedAuthor(BaseModel):
    author: AuthorView
    token: str = Field(description="Keep this secret on the device; send it as X-Andaaz-Author.")


class NameBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str = Field(max_length=200)


class PublishBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    share_transcript: bool = False


class CommentBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=5000)


class CommentView(BaseModel):
    comment_id: str
    author_name: str
    text: str
    created_at: str
    mine: bool
    can_delete: bool


class LoveView(BaseModel):
    love_count: int
    loved_by_me: bool


class CommunityCard(BaseModel):
    recipe_id: str
    title: str | None
    cook_name: str | None
    author_name: str | None
    published_at: str | None
    languages: list[str]
    ingredient_count: int
    step_count: int
    highlights: list[str]
    cue_types: list[str]
    love_count: int
    comment_count: int

    @classmethod
    def of(cls, r: RecipeRecord) -> CommunityCard:
        recipe = r.recipe
        return cls(
            recipe_id=r.recipe_id, title=r.title or (recipe.dish_name if recipe else None), cook_name=r.cook_name,
            author_name=r.author_name, published_at=r.published_at, languages=r.languages,
            ingredient_count=len(recipe.ingredients) if recipe else 0, step_count=len(recipe.steps) if recipe else 0,
            highlights=[i.name for i in recipe.ingredients[:5]] if recipe else [],
            cue_types=sorted({s.cue.type.value for s in recipe.steps if s.cue}) if recipe else [],
            love_count=len(r.lovers), comment_count=r.comment_count,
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
