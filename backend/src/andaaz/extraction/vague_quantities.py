"""Common vague kitchen amounts in Hindi and English, with the range we assume for each.

Used two ways: as guidance in the LLM prompt, and directly by the offline extractor. Every range here
is an assumption and is always shown to the user for confirmation, never presented as fact.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from andaaz.schema import ApproxRange


@dataclass(frozen=True)
class VagueAmount:
    key: str
    pattern: re.Pattern[str]
    approx: ApproxRange | None
    assumption: str


def _p(*alternatives: str) -> re.Pattern[str]:
    return re.compile(r"(?<!\w)(?:" + "|".join(alternatives) + r")(?!\w)", re.IGNORECASE)


VAGUE_AMOUNTS: tuple[VagueAmount, ...] = (
    VagueAmount(
        "pinch",
        _p(r"(?:ek\s+)?chutki(?:\s+(?:bhar|bhr))?", r"(?:a\s+)?pinch(?:\s+of)?", r"चुटकी(?:\s+भर)?"),
        ApproxRange(min=0.125, max=0.25, unit="tsp"),
        "A pinch is usually about 1/8 to 1/4 teaspoon.",
    ),
    VagueAmount(
        "handful",
        _p(r"(?:ek\s+)?mutthi(?:\s+bhar)?", r"(?:ek\s+)?muthi(?:\s+bhar)?", r"(?:a\s+)?handful(?:\s+of)?", r"मुट्ठी(?:\s+भर)?"),
        ApproxRange(min=0.25, max=0.5, unit="cup"),
        "A handful is usually about 1/4 to 1/2 cup, depending on the hand.",
    ),
    VagueAmount(
        "to_taste",
        _p(r"swaad\s+(?:anusaar|anusar|ke\s+hisaab\s+se)", r"swad\s+anusar", r"to\s+taste", r"as\s+per\s+taste",
           r"स्वाद\s+(?:अनुसार|के\s+हिसाब\s+से)"),
        None,
        "Left to taste; no amount was given. Add a little, taste, adjust.",
    ),
    VagueAmount(
        "little",
        _p(r"thoda(?:\s+sa)?", r"thodi(?:\s+si)?", r"thora(?:\s+sa)?", r"a\s+little(?:\s+bit)?", r"a\s+bit(?:\s+of)?",
           r"थोड़ा(?:\s+सा)?", r"थोड़ी(?:\s+सी)?", r"थोडा(?:\s+सा)?"),
        ApproxRange(min=0.5, max=1, unit="tsp"),
        "'A little' was read as about 1/2 to 1 teaspoon for a spice; please adjust for this ingredient.",
    ),
    VagueAmount(
        "dash",
        _p(r"(?:a\s+)?dash(?:\s+of)?", r"(?:a\s+)?splash(?:\s+of)?", r"(?:a\s+)?drizzle(?:\s+of)?"),
        None,
        "A dash or splash is a small, unmeasured pour; add a little at a time.",
    ),
    VagueAmount(
        "some",
        _p(r"kuch", r"some", r"कुछ"),
        None,
        "'Some' gives no amount; please fill it in.",
    ),
    VagueAmount(
        "lots",
        _p(r"(?:bahut|bohot|bhot)(?:\s+sara|\s+saara)?", r"a\s+lot\s+of", r"plenty\s+of", r"बहुत(?:\s+सारा)?"),
        None,
        "'A lot' gives no amount; please fill it in.",
    ),
    VagueAmount(
        "as_needed",
        _p(r"(?:zaroorat|jarurat|jaroorat)\s+(?:ke\s+)?(?:anusaar|hisaab\s+se)", r"as\s+(?:needed|required)", r"जरूरत\s+(?:के\s+)?(?:अनुसार|हिसाब\s+से)"),
        None,
        "Added as needed; no amount was given.",
    ),
)


def match_vague(text: str) -> tuple[VagueAmount, str] | None:
    """First vague amount found in ``text``, with the exact words that matched."""
    best: tuple[int, VagueAmount, str] | None = None
    for amount in VAGUE_AMOUNTS:
        m = amount.pattern.search(text)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), amount, m.group(0))
    return (best[1], best[2]) if best else None


def prompt_guidance() -> str:
    """The lexicon rendered for the LLM system prompt."""
    lines = []
    for a in VAGUE_AMOUNTS:
        rng = f"{a.approx.min:g}-{a.approx.max:g} {a.approx.unit}" if a.approx else "no range (approx = null)"
        lines.append(f"- {a.key}: {rng}. {a.assumption}")
    return "\n".join(lines)
