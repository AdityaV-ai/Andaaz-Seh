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

_NUM = r"\d+\s+\d+/\d+|\d+\s?[½¼¾⅓⅔⅕⅛]|\d+(?:[./]\d+)?|½|¼|¾|⅓|⅔|⅕|⅛|" + "|".join(sorted((re.escape(w) for w in lx.NUMBER_WORDS), key=len, reverse=True))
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
    fractions = {"½": 0.5, "¼": 0.25, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3, "⅕": 0.2, "⅛": 0.125}
    if token in fractions:
        return fractions[token]
    if token and token[-1] in fractions and token[:-1].strip().isdigit():  # "1½"
        return int(token[:-1].strip()) + fractions[token[-1]]
    mixed = re.fullmatch(r"(\d+)\s+(\d+)/(\d+)", token)  # "1 1/2"
    if mixed and int(mixed.group(3)):
        return int(mixed.group(1)) + int(mixed.group(2)) / int(mixed.group(3))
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


_LIST_HEADER = re.compile(r"^\W*(?:ingredients?|saamagri|samagri|सामग्री)\b[^\n]*$", re.IGNORECASE | re.MULTILINE)
_HEADING = re.compile(r"^\W*(?:ingredients?|method|instructions?|steps|saamagri|vidhi|सामग्री|विधि)\b[^.]{0,40}:?$|^[^.]{0,60}:$",
                      re.IGNORECASE)
# "Salt (नमक) - 1 tsp", "Onion, chopped – ½ cup", "Ghee: 2 tbsp"
_LIST_LINE = re.compile(r"^\s*[-•*·▪]?\s*(?P<name>[^\n:–—]{2,80}?)\s+[-–—:]\s+(?P<qty>[^\n]{1,50})$")
# "2 cups rice", "- ½ tsp haldi"
_QTY_FIRST = re.compile(rf"^\s*[-•*·▪]?\s*(?P<qty>(?:{_NUM})\s*(?:{_UNIT_ALTS})?)\s+(?:of\s+)?(?P<name>[^\n]{{2,80}})$", re.IGNORECASE)
_METHOD_START = re.compile(r"^\W*(?:method|instructions?|directions|steps|preparation|vidhi|विधि|how to make)\b", re.IGNORECASE)
_COUNT_WORDS = re.compile(r"(?<!\w)(?:nos?\.?|numbers?|pcs?|pieces?)(?!\w)", re.IGNORECASE)


def _parse_amount(text: str) -> Quantity:
    """An amount written on its own ('1 tsp', '2 nos', '½ cup', 'to taste', 'a large pinch')."""
    text = text.strip(" .,")
    m = _MEASURE.search(text)
    if m:
        value = _parse_number(m.group("num"))
        unit_idx = next(i for i in range(len(lx.UNITS)) if m.group(f"u{i}"))
        _frag, unit, _needs, assumption = lx.UNITS[unit_idx]
        if value is not None:
            return Quantity(text=text, approx=ApproxRange(min=value, max=value, unit=unit), assumption=assumption)
    vague = match_vague(text)
    if vague:
        amount, _words = vague
        return Quantity(text=text, approx=amount.approx, assumption=amount.assumption)
    num = re.match(rf"^(?P<num>{_NUM})(?!\w)", text, re.IGNORECASE)
    if num and (_COUNT_WORDS.search(text) or text == num.group(0)):
        value = _parse_number(num.group("num"))
        if value is not None:
            return Quantity(text=text, approx=ApproxRange(min=value, max=value, unit="piece"))
    # Written, but in words we don't model ("a dash"): keep the words, no invented range.
    return Quantity(text=text or None, approx=None, assumption="Written as words; no exact amount." if text else None)


def _written_ingredient_list(transcript: str) -> list[ExtractedIngredient]:
    """Lines under an 'Ingredients' heading, in 'name - amount' or 'amount name' form, exactly as written."""
    header = _LIST_HEADER.search(transcript)
    if not header:
        return []
    out: list[ExtractedIngredient] = []
    blank_run = 0
    for raw in transcript[header.end():].split("\n"):
        line = raw.strip()
        if not line:
            blank_run += 1
            if out and blank_run >= 2:
                break
            continue
        blank_run = 0
        if _METHOD_START.match(line):
            break
        m = _LIST_LINE.match(line)
        if m:
            name, qty = m.group("name"), m.group("qty")
        else:
            q = _QTY_FIRST.match(line)
            if not q:
                # A sub-heading inside the list ("For the tadka", "Masala coating ke lie") is skipped;
                # anything longer or with digits means the list is over.
                if out and (len(line) > 40 or re.search(r"\d", line)):
                    break
                continue
            qty, name = q.group("qty"), q.group("name")
        name = name.strip(" ,;-–")
        if not name or len(name) > 80:
            continue
        quantity = _parse_amount(qty)
        out.append(ExtractedIngredient(
            name=name, quantity=quantity,
            needs_confirmation=quantity.approx is None or quantity.assumption is not None,
            source_quote=line,
        ))
    return out


class OfflineExtractor:
    name = "offline-rules"

    def extract(self, transcript: str) -> ExtractedRecipe:
        sentences = _split_sentences(transcript)
        dish = _dish_name(transcript)
        dish_span = dish[1] if dish else (-1, -1)

        mentions = _find_mentions(sentences)
        mentioned_sentences = {m.sentence_start for m in mentions}

        # A written ingredient list (e.g. a video description) is the most exact source: use it as is.
        written = _written_ingredient_list(transcript)
        written_lines = {w.source_quote for w in written}
        ingredients: dict[str, ExtractedIngredient] = {} if not written else {f"{i}:{w.name}": w for i, w in enumerate(written)}
        for mention in ([] if written else mentions):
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

        # A long narrated source (a cooking video) is mostly talk; there, a step must be clearly about the food.
        strict = len(sentences) > 40
        steps: list[ExtractedStep] = []
        for offset, sentence in sentences:
            if strict:
                about_food = (offset in mentioned_sentences or lx.UTENSILS.search(sentence)
                              or lx.DURATION.search(sentence) or _cue_for(sentence))
                if not about_food or lx.NARRATION.search(sentence) or len(sentence.split()) < 4:
                    continue
            if lx.INGREDIENT_LIST_MARKERS.search(sentence) or not lx.COOKING_VERBS.search(sentence):
                continue
            if _LIST_LINE.match(sentence) or sentence in written_lines or _HEADING.match(sentence):
                continue  # a line of the written ingredient list, or a heading, isn't a step
            verbs = [m.group(0).lower() for m in lx.COOKING_VERBS.finditer(sentence)]
            if all(lx.WEAK_VERBS.fullmatch(v) for v in verbs):
                # "keep watching", "let's start": only count it if it's clearly about the food
                about_food = offset in mentioned_sentences or _cue_for(sentence) or lx.DURATION.search(sentence)
                if not about_food:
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
