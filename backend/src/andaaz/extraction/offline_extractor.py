"""Deterministic, offline extractor for local development and as an evaluation baseline.

It only recognises ingredients in its lexicon, so it misses unusual ones; it never invents anything,
and every quote is an exact slice of the transcript. The LLM extractor is the production path.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from andaaz.extraction import lexicon as lx
from andaaz.extraction.vague_quantities import VAGUE_AMOUNTS, match_vague
from andaaz.schema import (
    ApproxRange,
    Cue,
    CueType,
    ExtractedIngredient,
    ExtractedRecipe,
    ExtractedStep,
    Quantity,
)

_NUM = r"\d+(?:[./]\d+)?|½|¼|¾|" + "|".join(sorted((re.escape(w) for w in lx.NUMBER_WORDS), key=len, reverse=True))
_UNIT_ALTS = "|".join(f"(?P<u{i}>{frag})" for i, (frag, *_rest) in enumerate(lx.UNITS))
_MEASURE = re.compile(rf"(?<!\w)(?P<num>{_NUM})\s*(?:(?:{_UNIT_ALTS})(?!\w))", re.IGNORECASE)
_BARE_NUMBER = re.compile(rf"(?<!\w)(?P<num>{_NUM})\s*$", re.IGNORECASE)
_SENTENCE_END = re.compile(r"(?<=[.!?।])\s+|\n+")

_INGREDIENT_PATTERNS = [(name, lx.alias_pattern(aliases)) for name, aliases in lx.INGREDIENTS.items()]


@dataclass
class _Mention:
    name: str
    start: int
    end: int
    sentence: str
    sentence_start: int


def _parse_number(token: str) -> float | None:
    token = token.strip().lower()
    fractions = {"½": 0.5, "¼": 0.25, "¾": 0.75}
    if token in fractions:
        return fractions[token]
    if token in lx.NUMBER_WORDS:
        return lx.NUMBER_WORDS[token]
    try:
        if "/" in token:
            a, b = token.split("/", 1)
            return float(a) / float(b)
        return float(token)
    except (ValueError, ZeroDivisionError):
        return None


def _split_sentences(text: str) -> list[tuple[int, str]]:
    """(offset, sentence) pairs; long spoken run-ons are also split at 'then / phir / uske baad'."""
    out: list[tuple[int, str]] = []
    pos = 0
    for chunk in _SENTENCE_END.split(text):
        start = text.find(chunk, pos)
        pos = start + len(chunk)
        sub_pos = 0
        pieces = lx.SENTENCE_CONNECTORS.split(chunk)
        for piece in pieces:
            s = chunk.find(piece, sub_pos)
            sub_pos = s + len(piece)
            stripped = piece.strip(" ,;")
            if len(stripped) >= 3:
                out.append((start + s + piece.find(stripped), stripped))
    return out


def _find_mentions(sentences: list[tuple[int, str]]) -> list[_Mention]:
    mentions: list[_Mention] = []
    for offset, sentence in sentences:
        taken: list[tuple[int, int]] = []
        for name, pattern in _INGREDIENT_PATTERNS:
            for m in pattern.finditer(sentence):
                if any(m.start() < e and s < m.end() for s, e in taken):
                    continue
                taken.append((m.start(), m.end()))
                mentions.append(_Mention(name, m.start(), m.end(), sentence, offset))
    mentions.sort(key=lambda m: (m.sentence_start, m.start))
    return mentions


def _quantity_for(mention: _Mention) -> Quantity:
    sentence = mention.sentence
    left = sentence[max(0, mention.start - 45) : mention.start]
    right = sentence[mention.end : mention.end + 35]

    # 1. Measured amount just before ("do chammach tel", "2 cups rice") or just after ("salt, 1 tsp").
    measured = [m for m in _MEASURE.finditer(left) if left[m.end():].strip(" ,-") in ("", "of", "ka", "ki", "ke")]
    if not measured:
        first_right = _MEASURE.search(right)
        if first_right and right[: first_right.start()].strip(" ,:-") == "":
            measured = [first_right]
    if measured:
        m = measured[-1]
        value = _parse_number(m.group("num"))
        unit_idx = next(i for i in range(len(lx.UNITS)) if m.group(f"u{i}"))
        _frag, unit, needs, assumption = lx.UNITS[unit_idx]
        if value is not None:
            return Quantity(text=m.group(0).strip(), approx=ApproxRange(min=value, max=value, unit=unit), assumption=assumption)

    # 2. Vague amount directly before ("thoda sa namak").
    vague = _vague_ending(left)
    if vague:
        return vague

    # 3. A bare count for countable things ("do pyaaz", "3 tomatoes").
    if mention.name in lx.COUNTABLE:
        bare = _BARE_NUMBER.search(left)
        if bare:
            value = _parse_number(bare.group("num"))
            if value is not None and bare.group("num").lower() not in ("a", "an"):
                return Quantity(text=bare.group(0).strip(), approx=ApproxRange(min=value, max=value, unit="piece"))

    # 4. Vague amount directly after ("namak swaad anusaar").
    head = right.lstrip(" ,:-")
    found = match_vague(head)
    if found:
        amount, words = found
        if head.lower().startswith(words.lower()):
            return Quantity(text=words, approx=amount.approx, assumption=amount.assumption)

    return Quantity()


def _vague_ending(left: str) -> Quantity | None:
    """A vague amount that ends right where the ingredient name starts."""
    tail = left[-30:]
    for amount in VAGUE_AMOUNTS:
        for m in amount.pattern.finditer(tail):
            if tail[m.end():].strip(" ,-").lower() in ("", "of", "ka", "ki", "ke"):
                return Quantity(text=m.group(0), approx=amount.approx, assumption=amount.assumption)
    return None


def _cue_for(sentence: str) -> Cue | None:
    for cue_type in ("sound", "smell", "look", "taste", "feel"):
        m = lx.CUE_PATTERNS[cue_type].search(sentence)
        if not m:
            continue
        lead = None
        for lm in lx.CUE_LEAD.finditer(sentence):
            if lm.start() <= m.start():
                lead = lm
        if not lead:
            # Hindi puts "until" after the verb: "pyaaz ko sunehra hone tak bhuno" -> "pyaaz ko sunehra hone tak".
            post = re.search(r"[^,.;।]*?(?<!\w)(?:tak|तक)(?!\w)", sentence, re.IGNORECASE)
            if post and post.start() <= m.start() < post.end():
                return Cue(type=CueType(cue_type), text=post.group(0).strip(" ,.;।")[:300])
        text = sentence[lead.start():] if lead else sentence
        if lead:
            # "jab jeera chatakne lage tab pyaaz daalo" -> keep only the condition.
            text = re.split(r"\s+(?:tab|then|toh|to|तब|तो)\s+|,", text, maxsplit=1, flags=re.IGNORECASE)[0]
        return Cue(type=CueType(cue_type), text=text.strip(" ,.;।")[:300])
    return None


def _dish_name(text: str) -> tuple[str, tuple[int, int]] | None:
    """The dish name and its span in the transcript (ingredient words inside it are not ingredients)."""
    head = text[:400]
    for pattern in lx.DISH_PATTERNS:
        m = pattern.search(head)
        if m:
            dish = re.sub(r"^(?:a|an|the|ek)\s+", "", m.group("dish").strip(), flags=re.IGNORECASE)
            dish = re.sub(r"\s+(?:recipe|today|aaj)$", "", dish, flags=re.IGNORECASE)
            # "aloo gobhi for four people" / "aloo gobhi chaar logon ke liye" -> "aloo gobhi"
            dish = re.sub(r"\s+(?:for\s+\S+\s+(?:people|persons|of us)|\S+\s+logon\s+ke\s+liye)\b.*$", "", dish, flags=re.IGNORECASE)
            if 2 <= len(dish) <= 50:
                return dish[:1].upper() + dish[1:], m.span("dish")
    return None


class OfflineExtractor:
    name = "offline-rules"

    def extract(self, transcript: str) -> ExtractedRecipe:
        sentences = _split_sentences(transcript)
        dish = _dish_name(transcript)
        dish_span = dish[1] if dish else (-1, -1)

        ingredients: dict[str, ExtractedIngredient] = {}
        for mention in _find_mentions(sentences):
            abs_start = mention.sentence_start + mention.start
            if dish_span[0] <= abs_start < dish_span[1]:
                continue
            quantity = _quantity_for(mention)
            existing = ingredients.get(mention.name)
            if existing and existing.quantity.text is not None:
                continue
            if existing and quantity.text is None:
                continue
            ingredients[mention.name] = ExtractedIngredient(
                name=mention.name,
                quantity=quantity,
                needs_confirmation=quantity.text is None or quantity.assumption is not None,
                source_quote=mention.sentence,
            )

        steps: list[ExtractedStep] = []
        for _offset, sentence in sentences:
            if lx.INGREDIENT_LIST_MARKERS.search(sentence) or not lx.COOKING_VERBS.search(sentence):
                continue
            duration = lx.DURATION.search(sentence)
            steps.append(
                ExtractedStep(
                    order=len(steps) + 1,
                    instruction=sentence[:1].upper() + sentence[1:].rstrip(" ,;"),
                    cue=_cue_for(sentence),
                    duration_hint=duration.group(0) if duration else None,
                    source_quote=sentence,
                )
            )

        servings = lx.SERVINGS.search(transcript)
        ambiguities = [f"No amount was said for {i.name.lower()}." for i in ingredients.values() if i.quantity.text is None]
        if not ingredients:
            ambiguities.append("No ingredients were recognised. The offline extractor only knows common Indian ingredients.")
        if not steps:
            ambiguities.append("No cooking steps were recognised.")

        return ExtractedRecipe(
            dish_name=dish[0] if dish else None,
            servings_stated=servings.group(0) if servings else None,
            ingredients=list(ingredients.values()),
            steps=steps,
            ambiguities=ambiguities,
        )
