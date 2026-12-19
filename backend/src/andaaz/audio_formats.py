"""Accepted audio types and how Amazon Transcribe names them."""

from __future__ import annotations

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_AUDIO_SECONDS = 5 * 60

# MIME type (without parameters) -> (Transcribe MediaFormat, file extension)
AUDIO_TYPES: dict[str, tuple[str, str]] = {
    "audio/webm": ("webm", "webm"),
    "audio/ogg": ("ogg", "ogg"),
    "audio/mp4": ("mp4", "m4a"),
    "audio/x-m4a": ("m4a", "m4a"),
    "audio/m4a": ("m4a", "m4a"),
    "audio/mpeg": ("mp3", "mp3"),
    "audio/mp3": ("mp3", "mp3"),
    "audio/wav": ("wav", "wav"),
    "audio/x-wav": ("wav", "wav"),
    "audio/wave": ("wav", "wav"),
    "audio/flac": ("flac", "flac"),
    "video/webm": ("webm", "webm"),  # some browsers label audio-only recordings this way
    "video/mp4": ("mp4", "m4a"),
}


def base_type(content_type: str) -> str:
    return content_type.split(";", 1)[0].strip().lower()


def is_supported(content_type: str) -> bool:
    return base_type(content_type) in AUDIO_TYPES


def media_format(content_type: str) -> str:
    return AUDIO_TYPES[base_type(content_type)][0]


def extension(content_type: str) -> str:
    return AUDIO_TYPES[base_type(content_type)][1]
