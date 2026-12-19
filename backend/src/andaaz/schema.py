"""The recipe shape. Single source of truth; frontend/src/api/types.ts mirrors it.

Two layers:
- ``Extracted*`` models are what an extractor (LLM or offline) must return.
- ``Recipe``/``Ingredient``/``Step`` add server-assigned ids and verification flags.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

UNITS = (
    "tsp", "tbsp", "cup", "katori", "glass", "pinch", "handful",
    "g", "kg", "ml", "l", "piece", "clove", "inch", "sprig", "leaf",
)


class CueType(StrEnum):
    LOOK = "look"
    SMELL = "smell"
    SOUND = "sound"
    FEEL = "feel"
    TASTE = "taste"


class ApproxRange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min: float = Field(ge=0, description="Lower bound of the amount.")
    max: float = Field(ge=0, description="Upper bound of the amount; equals min for an exact amount.")
    unit: str = Field(min_length=1, max_length=20, description=f"Unit, preferably one of: {', '.join(UNITS)}.")

    @model_validator(mode="after")
    def _ordered(self) -> ApproxRange:
        if self.max < self.min:
            self.min, self.max = self.max, self.min
        return self


class Quantity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, description="The amount exactly as spoken, e.g. 'thoda sa', '2 cups'. Null if never said.")
    approx: ApproxRange | None = Field(default=None, description="Explicit range. Null when no amount was said.")
    assumption: str | None = Field(default=None, description="Why this range was chosen, when the spoken amount was vague.")


class Cue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: CueType
    text: str = Field(min_length=1, max_length=300, description="The sensory signal, e.g. 'onions turn golden brown'.")


class ExtractedIngredient(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    quantity: Quantity = Field(default_factory=Quantity)
    needs_confirmation: bool = Field(description="True when the amount is vague, assumed or missing.")
    source_quote: str = Field(min_length=1, description="Exact transcript text this ingredient came from.")


class ExtractedStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order: int = Field(ge=1)
    instruction: str = Field(min_length=1, max_length=600)
    cue: Cue | None = None
    duration_hint: str | None = Field(default=None, max_length=120)
    source_quote: str = Field(min_length=1)


class ExtractedRecipe(BaseModel):
    """What the extractor returns. Only facts present in the transcript."""

    model_config = ConfigDict(extra="forbid")

    dish_name: str | None = Field(default=None, max_length=160)
    servings_stated: str | None = Field(default=None, max_length=80)
    ingredients: list[ExtractedIngredient] = Field(default_factory=list)
    steps: list[ExtractedStep] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list, description="Things that could not be resolved from the transcript.")


class Ingredient(ExtractedIngredient):
    id: str
    quote_verified: bool


class Step(ExtractedStep):
    id: str
    quote_verified: bool


class Recipe(BaseModel):
    dish_name: str | None = None
    servings_stated: str | None = None
    languages: list[str] = Field(default_factory=list)
    ingredients: list[Ingredient] = Field(default_factory=list)
    steps: list[Step] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)
    extractor: str = Field(description="Which extractor produced this recipe, e.g. 'bedrock:<model>' or 'offline-rules'.")


class Confirmation(BaseModel):
    """A user's decision on one ingredient amount. Stored apart from model output."""

    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, max_length=80)
    approx: ApproxRange | None = None
    confirmed_at: str | None = None

    @field_validator("text")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        v = v.strip() if v else v
        return v or None
