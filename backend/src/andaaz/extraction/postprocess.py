"""Turns raw extractor output into a stored Recipe and enforces the honesty rules in code.

Whatever the extractor returned, after this step:
- an amount that was never spoken has no range (approx is null) and needs confirmation;
- any vague or assumed amount needs confirmation;
- every item says whether its source quote was found in the transcript.
"""

from __future__ import annotations

from andaaz.extraction.quote_check import normalize, quote_in_transcript
from andaaz.extraction.vague_quantities import match_vague
from andaaz.schema import ExtractedRecipe, Ingredient, Quantity, Recipe, Step


def _clean_opt(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped or stripped.lower() in {"null", "none", "n/a"}:
        return None
    return stripped


def finalize(extracted: ExtractedRecipe, transcript: str, languages: list[str], extractor_name: str) -> Recipe:
    norm = normalize(transcript)
    ambiguities = list(dict.fromkeys(a.strip() for a in extracted.ambiguities if a.strip()))

    ingredients: list[Ingredient] = []
    for i, ing in enumerate(extracted.ingredients, start=1):
        q = Quantity(
            text=_clean_opt(ing.quantity.text),
            approx=ing.quantity.approx,
            assumption=_clean_opt(ing.quantity.assumption),
        )
        needs = ing.needs_confirmation
        if q.text is None and q.approx is not None and not q.assumption:
            # A range with no spoken amount and no stated assumption is an unexplained guess. Drop it.
            q = Quantity(text=None, approx=None, assumption=None)
        if q.text is None:
            needs = True
        if q.assumption or (q.text and match_vague(q.text)):
            needs = True
        ingredients.append(
            Ingredient(
                id=f"i{i}",
                name=ing.name.strip(),
                quantity=q,
                needs_confirmation=needs,
                source_quote=ing.source_quote.strip(),
                quote_verified=quote_in_transcript(ing.source_quote, norm),
            )
        )

    steps: list[Step] = []
    for n, st in enumerate(sorted(extracted.steps, key=lambda s: s.order), start=1):
        steps.append(
            Step(
                id=f"s{n}",
                order=n,
                instruction=st.instruction.strip(),
                cue=st.cue,
                duration_hint=_clean_opt(st.duration_hint),
                source_quote=st.source_quote.strip(),
                quote_verified=quote_in_transcript(st.source_quote, norm),
            )
        )

    unverified = [x.name for x in ingredients if not x.quote_verified]
    if unverified:
        ambiguities.append(
            "Could not find the exact words for: " + ", ".join(unverified) + ". Check these against the transcript."
        )

    return Recipe(
        dish_name=(extracted.dish_name or "").strip() or None,
        servings_stated=extracted.servings_stated,
        languages=languages,
        ingredients=ingredients,
        steps=steps,
        ambiguities=ambiguities,
        extractor=extractor_name,
    )
