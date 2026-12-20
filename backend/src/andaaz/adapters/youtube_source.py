"""Reads YouTube metadata, description and captions with yt-dlp (Unlicense). Never downloads the video."""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.request
from typing import Any

from andaaz.languages import OFFLINE_READABLE, TRANSLATION_HEADER
from andaaz.video import (
    MAX_VIDEO_SECONDS,
    VideoContent,
    VideoInfo,
    VideoUnavailable,
    assemble_captions,
    canonical_url,
    pick_caption_track,
    recipe_section,
)

log = logging.getLogger("andaaz.video")

CACHE_SECONDS = 10 * 60
MAX_CAPTION_BYTES = 5 * 1024 * 1024


class YtDlpVideoSource:
    name = "youtube"

    def __init__(self, extract: Any = None, fetch: Any = None):
        """``extract(url) -> info dict`` and ``fetch(url) -> bytes`` are injectable for tests."""
        self._extract = extract or _extract_with_ytdlp
        self._fetch = fetch or _http_get
        self._cache: dict[str, tuple[float, dict]] = {}
        self._lock = threading.Lock()

    def _info(self, video_id: str) -> dict:
        with self._lock:
            hit = self._cache.get(video_id)
            if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
                return hit[1]
        try:
            info = self._extract(canonical_url(video_id))
        except Exception as exc:
            log.warning("video lookup failed", extra={"video_id": video_id, "error": type(exc).__name__})
            raise VideoUnavailable(
                "VIDEO_UNAVAILABLE",
                "We couldn't open that video. It may be private, age-restricted, removed, or YouTube may be busy. "
                "Check the link and try again.",
            ) from exc
        with self._lock:
            self._cache[video_id] = (time.monotonic(), info)
        return info

    def lookup(self, video_id: str) -> VideoInfo:
        info = self._info(video_id)
        track = pick_caption_track(info.get("subtitles") or {}, info.get("automatic_captions") or {}, info.get("language"))
        recipe_text, has_list = recipe_section(info.get("description") or "")
        duration = info.get("duration")
        problem = None
        if info.get("live_status") in ("is_live", "is_upcoming", "post_live") or info.get("is_live"):
            problem = "This is a live stream. Try again once it's an ordinary video."
        elif duration and duration > MAX_VIDEO_SECONDS:
            problem = "That video is over an hour long. Pick one that covers a single recipe."
        elif not track and not has_list:
            problem = "This video has no captions and no written recipe in its description, so there's nothing for us to read."
        thumbs = info.get("thumbnails") or []
        thumb = info.get("thumbnail") or (thumbs[-1].get("url") if thumbs else None)
        return VideoInfo(
            video_id=video_id,
            url=canonical_url(video_id),
            title=(info.get("title") or "Untitled video")[:300],
            channel=info.get("channel") or info.get("uploader"),
            duration_seconds=int(duration) if duration else None,
            thumbnail_url=thumb,
            caption_language=track[0] if track else None,
            caption_kind=track[1] if track else None,
            has_ingredient_list=has_list,
            usable=problem is None,
            problem=problem,
        )

    def read(self, video_id: str) -> VideoContent:
        meta = self.lookup(video_id)
        if not meta.usable:
            raise VideoUnavailable("VIDEO_NOT_USABLE", meta.problem or "We can't make a recipe from this video.")
        info = self._info(video_id)
        recipe_text, _ = recipe_section(info.get("description") or "")
        captions = ""
        if meta.caption_language:
            pool = (info.get("subtitles") or {}) if meta.caption_kind == "creator" else (info.get("automatic_captions") or {})
            track = next((t for t in pool.get(meta.caption_language, []) if t.get("ext") == "json3"), None)
            if track:
                try:
                    raw = self._fetch(track["url"])
                    captions = assemble_captions(json.loads(raw).get("events", []))
                except Exception as exc:
                    log.warning("caption download failed", extra={"video_id": video_id, "error": type(exc).__name__})
                    if not meta.has_ingredient_list:
                        raise VideoUnavailable(
                            "CAPTIONS_FAILED", "We couldn't read the video's captions just now. Please try again."
                        ) from exc
        # Captions in a language the offline reader can't read (Tamil, Bengali…): add YouTube's English
        # auto-translation alongside, never instead.
        base = (meta.caption_language or "").split("-")[0]
        if captions and base and base not in OFFLINE_READABLE:
            auto = info.get("automatic_captions") or {}
            track = next((t for t in auto.get("en", []) if t.get("ext") == "json3"), None)
            if track:
                try:
                    english = assemble_captions(json.loads(self._fetch(track["url"])).get("events", []))
                    if english:
                        captions = f"{captions}\n\n{TRANSLATION_HEADER.replace('Whisper', 'YouTube')}\n{english}"
                except Exception as exc:
                    log.warning("caption translation failed", extra={"video_id": video_id, "error": type(exc).__name__})
        return VideoContent(info=meta, captions=captions, recipe_text=recipe_text)


def _extract_with_ytdlp(url: str) -> dict:
    import yt_dlp

    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True, "socket_timeout": 20}
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False)


def _http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Andaaz Se recipe reader)"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read(MAX_CAPTION_BYTES)


def youtube_available() -> bool:
    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        return False
    return True
