"""Indian languages a recording can be in, and how each speech-to-text engine names them.

Whisper (local) supports all of these. Amazon Transcribe language codes are listed where Transcribe
documents a batch model for them; check `scripts/preflight.py` output in your region before relying on one.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    code: str            # short code used across the app (ISO 639-1)
    name: str            # English name
    native: str          # name in its own script
    whisper: str | None  # Whisper language code
    transcribe: str | None  # Amazon Transcribe batch language code
    script: str          # writing system, for fonts


LANGUAGES: tuple[Language, ...] = (
    Language("hi", "Hindi", "हिन्दी", "hi", "hi-IN", "devanagari"),
    Language("en", "English", "English", "en", "en-IN", "latin"),
    Language("bn", "Bengali", "বাংলা", "bn", "bn-IN", "bengali"),
    Language("ta", "Tamil", "தமிழ்", "ta", "ta-IN", "tamil"),
    Language("te", "Telugu", "తెలుగు", "te", "te-IN", "telugu"),
    Language("mr", "Marathi", "मराठी", "mr", "mr-IN", "devanagari"),
    Language("gu", "Gujarati", "ગુજરાતી", "gu", "gu-IN", "gujarati"),
    Language("kn", "Kannada", "ಕನ್ನಡ", "kn", "kn-IN", "kannada"),
    Language("ml", "Malayalam", "മലയാളം", "ml", "ml-IN", "malayalam"),
    Language("pa", "Punjabi", "ਪੰਜਾਬੀ", "pa", "pa-IN", "gurmukhi"),
    Language("ur", "Urdu", "اردو", "ur", None, "arabic"),
    Language("as", "Assamese", "অসমীয়া", "as", None, "bengali"),
    Language("ne", "Nepali", "नेपाली", "ne", None, "devanagari"),
)

BY_CODE = {l.code: l for l in LANGUAGES}
BY_WHISPER = {l.whisper: l for l in LANGUAGES if l.whisper}
AUTO = "auto"

#: Heading the English translation sits under, in a stored transcript (the UI shows it as its own section).
TRANSLATION_HEADER = "English translation (by Whisper):"

# Languages the offline (rule-based) reader understands directly. Others are read via an English translation.
OFFLINE_READABLE = frozenset({"hi", "en"})


def normalize(code: str | None) -> str:
    """'ta-IN' / 'TA' / 'auto' / None -> 'ta' / 'auto'."""
    if not code:
        return AUTO
    base = code.strip().lower().split("-")[0]
    return base if base in BY_CODE else AUTO


def tag(code: str) -> str:
    """App code -> BCP-47 tag as stored on recipes ('ta' -> 'ta-IN')."""
    lang = BY_CODE.get(code)
    if lang is None:
        return code
    return lang.transcribe or f"{code}-IN"
