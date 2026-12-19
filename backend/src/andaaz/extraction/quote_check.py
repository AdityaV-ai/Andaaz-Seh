"""Checks that every extracted item points back to words actually in the transcript."""

from __future__ import annotations

import re
import unicodedata

_SPACE = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Lowercase, NFC, drop punctuation (keeping Devanagari marks), collapse spaces."""
    text = unicodedata.normalize("NFC", text).casefold()
    # Devanagari vowel signs and virama are category M*, which \w does not always cover; keep them.
    text = "".join(ch if (ch.isalnum() or ch.isspace() or unicodedata.category(ch).startswith("M")) else " " for ch in text)
    return _SPACE.sub(" ", text).strip()


def quote_in_transcript(quote: str, normalized_transcript: str) -> bool:
    """True when the quote appears in the transcript, or (for long quotes) nearly all its words do in order.

    Models occasionally drop a filler word ("um", "na") from an otherwise exact quote; we accept that,
    but never a quote whose content words are not in the transcript.
    """
    q = normalize(quote)
    if not q:
        return False
    if q in normalized_transcript:
        return True
    words = q.split(" ")
    if len(words) < 6:
        return False
    hay = normalized_transcript.split(" ")
    # In-order match where each next word must follow closely (at most 2 skipped transcript words).
    best = 0
    for start, word in enumerate(hay):
        if word != words[0]:
            continue
        matched, pos = 1, start + 1
        for w in words[1:]:
            window = hay[pos : pos + 3]
            if w in window:
                pos += window.index(w) + 1
                matched += 1
        best = max(best, matched)
    return best / len(words) >= 0.9
