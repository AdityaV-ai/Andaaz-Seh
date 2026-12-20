"""Production extractor: a Strands agent on Amazon Bedrock (Claude) with Pydantic structured output."""

from __future__ import annotations

import logging
from typing import Any

from pydantic import ValidationError

from andaaz.extraction.vague_quantities import prompt_guidance
from andaaz.ports import ExtractionError
from andaaz.schema import UNITS, ExtractedRecipe

log = logging.getLogger(__name__)

SYSTEM_PROMPT = f"""You turn a transcript of someone talking through a recipe into a structured recipe.
The speaker is usually a home cook in India speaking Hindi, English, or another Indian language (Bengali, Tamil,
Telugu, Marathi, Gujarati, Kannada, Malayalam, Punjabi, Urdu…), often mixed with English, in its own script or in
Latin script. The text may end with an "English translation (by Whisper):" section; use it to understand the
recipe, and quote from whichever part (original or translation) the item came from, copied exactly.

Rules, in order of importance:
1. Use only what is in the transcript. Never add an ingredient, step, amount, time or temperature the speaker
   did not say. If something is missing, leave it null and mention it in `ambiguities`.
2. Every ingredient and every step has `source_quote`: the exact words from the transcript, copied
   character for character in the transcript's own script and spelling. Do not translate or tidy the quote.
3. Amounts:
   - `quantity.text` is the amount exactly as spoken ("thoda sa", "do chammach", "2 cups"); null if none was said.
   - For a precise spoken amount, set `approx` with min = max and needs_confirmation = false.
   - For a vague amount, set `approx` to a sensible range, explain it in `assumption`, and set
     needs_confirmation = true. Typical readings:
{prompt_guidance()}
   - "chammach"/"spoon" without "chhota"/"bada" is ambiguous between a teaspoon and a tablespoon: pick the more
     likely one for that ingredient, say so in `assumption`, and set needs_confirmation = true.
   - If no amount was said, `quantity.text`, `approx` and `assumption` are all null and needs_confirmation = true.
   - Prefer these units: {", ".join(UNITS)}.
4. Steps are in the order the speaker does them. Write `instruction` as a short, clear imperative in English,
   keeping Indian ingredient names the speaker used (for example "Fry the onions until golden").
5. `cue` captures a sensory signal the speaker gave: look (colour, texture you can see), smell, sound
   (crackling, whistle), feel (softness), taste. Only one per step; null if none was said.
6. `duration_hint` only if the speaker gave a time or a count of pressure-cooker whistles.
7. `dish_name` and `servings_stated` only if said.
8. Ingredient names: short English name, with the Hindi name in brackets when the speaker used it,
   for example "Turmeric (haldi)".
"""


class BedrockExtractor:
    def __init__(self, model_id: str, region: str, max_tokens: int = 8000, agent_factory: Any = None):
        self.model_id = model_id
        self.region = region
        self.max_tokens = max_tokens
        self.name = f"bedrock:{model_id}"
        self._agent_factory = agent_factory or self._default_agent

    def _default_agent(self):
        # Imported lazily: Strands is heavy and not needed by the API Lambda's cold path.
        from strands import Agent
        from strands.models.bedrock import BedrockModel

        model = BedrockModel(model_id=self.model_id, region_name=self.region, max_tokens=self.max_tokens)
        return Agent(model=model, system_prompt=SYSTEM_PROMPT, callback_handler=None)

    def extract(self, transcript: str) -> ExtractedRecipe:
        prompt = f"Transcript:\n<transcript>\n{transcript}\n</transcript>\n\nReturn the structured recipe."
        last_error: Exception | None = None
        for attempt in (1, 2):  # one call plus at most one retry (PRD cost rule)
            try:
                agent = self._agent_factory()
                result = agent(prompt, structured_output_model=ExtractedRecipe)
                output = result.structured_output
                if output is None:
                    raise ValueError("model returned no structured output")
                return output if isinstance(output, ExtractedRecipe) else ExtractedRecipe.model_validate(output)
            except (ValidationError, ValueError) as exc:
                last_error = exc
                log.warning("extraction attempt %s returned invalid output: %s", attempt, type(exc).__name__)
            except Exception as exc:  # Bedrock / network / throttling errors
                last_error = exc
                log.warning("extraction attempt %s failed: %s", attempt, type(exc).__name__)
                if _is_permanent(exc):
                    break
        raise ExtractionError(
            "EXTRACTION_FAILED",
            "We couldn't turn this recording into a recipe. Please try again in a moment.",
        ) from last_error


def _is_permanent(exc: Exception) -> bool:
    code = getattr(exc, "response", {}).get("Error", {}).get("Code", "") if hasattr(exc, "response") else ""
    return code in {"AccessDeniedException", "ValidationException", "ResourceNotFoundException"}
