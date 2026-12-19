"""Parsing Amazon Transcribe output JSON."""

from __future__ import annotations

import json


class TranscriptParseError(Exception):
    pass


def parse_transcribe_output(raw: bytes | str) -> tuple[str, list[str]]:
    """Return (transcript text, detected language codes, most-spoken first)."""
    try:
        data = json.loads(raw)
        results = data["results"]
        text = " ".join(t.get("transcript", "") for t in results.get("transcripts", [])).strip()
    except (ValueError, KeyError, TypeError) as exc:
        raise TranscriptParseError("Transcribe output was not in the expected format") from exc

    languages: list[tuple[str, float]] = []
    for entry in results.get("language_codes", []) or []:
        code = entry.get("language_code")
        if code:
            languages.append((code, float(entry.get("duration_in_seconds") or 0)))
    if not languages and results.get("language_code"):
        languages.append((results["language_code"], 0.0))
    if not languages and data.get("language_code"):
        languages.append((data["language_code"], 0.0))
    ordered = [code for code, _ in sorted(languages, key=lambda x: x[1], reverse=True)]
    return text, list(dict.fromkeys(ordered))
