"""Reads YouTube metadata, description and captions with yt-dlp (Unlicense). Never downloads the video."""

from __future__ import annotations

import json
import logging
import re
import threading
import time
import urllib.error
import urllib.parse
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


# Why yt-dlp couldn't open a video, from its error text. "Definitive" reasons are about the video itself and
# are shown as they are; the others (YouTube's bot check on cloud servers, age gates, rate limits, network
# trouble) are about *us*, so we fall back to sources that still work and let the person paste the recipe.
_DEFINITIVE = (
    ("VIDEO_PRIVATE", ("private video",), "That video is private, so only its owner can watch it."),
    ("VIDEO_MEMBERS_ONLY", ("members-only", "join this channel"),
     "That video is only for the channel's paying members, so we can't read it."),
    ("VIDEO_REMOVED", ("has been removed", "no longer available", "does not exist", "been terminated",
                       "incomplete youtube id", "video unavailable"),
     "We couldn't find that video. It may have been removed, or the link may be incomplete."),
)
_AGE = ("confirm your age", "age-restricted", "age restricted", "inappropriate for some users")
AGE_PROBLEM = "YouTube only shows this video to signed-in adults, so we can't read its captions."
BLOCKED_PROBLEM = "YouTube didn't let us read this video's captions just now."


def classify_failure(message: str) -> tuple[str, str, bool]:
    """(code, safe message, definitive) for a yt-dlp failure message."""
    text = (message or "").lower()
    if any(k in text for k in _AGE):
        return "VIDEO_AGE_RESTRICTED", AGE_PROBLEM, False
    if "not a bot" in text or "sign in to confirm" in text:
        return "YOUTUBE_BLOCKED", BLOCKED_PROBLEM, False
    for code, keys, msg in _DEFINITIVE:
        if any(k in text for k in keys):
            return code, msg, True
    return "YOUTUBE_BLOCKED", BLOCKED_PROBLEM, False


class YtDlpVideoSource:
    name = "youtube"

    def __init__(self, extract: Any = None, fetch: Any = None, proxy: str | None = None, api_key: str | None = None):
        """``extract(url) -> info dict`` and ``fetch(url) -> bytes`` are injectable for tests.

        ``proxy`` routes yt-dlp and caption downloads through an HTTP(S) proxy, the reliable way past YouTube's
        bot check on cloud servers. ``api_key`` (YouTube Data API v3) gives the title and description when
        yt-dlp is blocked, so recipes with a written list in the description still work without a proxy.
        """
        self._extract = extract or (lambda url: _extract_with_ytdlp(url, proxy))
        self._fetch = fetch or (lambda url: _http_get(url, proxy))
        self._fetch_direct = fetch or (lambda url: _http_get(url, None))
        self._api_key = api_key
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
            code, message, definitive = classify_failure(str(exc))
            log.warning("video lookup failed", extra={"video_id": video_id, "error": type(exc).__name__, "reason": code})
            if definitive:
                raise VideoUnavailable(code, message) from exc
            info = self._fallback_info(video_id, code, message)
        with self._lock:
            self._cache[video_id] = (time.monotonic(), info)
        return info

    def _fallback_info(self, video_id: str, code: str, message: str) -> dict:
        """yt-dlp was refused: describe the video from sources that work from cloud servers."""
        if self._api_key:
            try:
                info = _data_api_info(video_id, self._api_key, self._fetch_direct)
            except VideoUnavailable:
                raise
            except Exception as exc:
                log.warning("data api lookup failed", extra={"video_id": video_id, "error": type(exc).__name__})
            else:
                info["_blocked"] = AGE_PROBLEM if info.pop("_age_restricted", False) else message
                return info
        try:
            info = _oembed_info(video_id, self._fetch_direct)
        except VideoUnavailable:
            raise
        except Exception as exc:
            log.warning("oembed lookup failed", extra={"video_id": video_id, "error": type(exc).__name__})
            raise VideoUnavailable(
                "YOUTUBE_UNREACHABLE", "We couldn't reach YouTube for that video just now. Check the link, or try again in a minute."
            ) from exc
        info["_blocked"] = message
        return info

    def lookup(self, video_id: str) -> VideoInfo:
        info = self._info(video_id)
        track = pick_caption_track(info.get("subtitles") or {}, info.get("automatic_captions") or {}, info.get("language"))
        recipe_text, has_list = recipe_section(info.get("description") or "")
        duration = info.get("duration")
        blocked = info.get("_blocked")
        problem = None
        can_paste = True
        if info.get("live_status") in ("is_live", "is_upcoming", "post_live") or info.get("is_live"):
            problem = "This is a live stream. Try again once it's an ordinary video."
            can_paste = False
        elif duration and duration > MAX_VIDEO_SECONDS:
            problem = "That video is over an hour long. Pick one that covers a single recipe."
            can_paste = False
        elif blocked and not has_list:
            problem = blocked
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
            can_paste=can_paste,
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


def _extract_with_ytdlp(url: str, proxy: str | None = None) -> dict:
    import yt_dlp

    # Few retries: on AWS a refusal is final, and the API has 29 seconds to answer including the fallbacks.
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True, "socket_timeout": 10,
            "retries": 1, "extractor_retries": 0}
    if proxy:
        opts["proxy"] = proxy
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False)


def _http_get(url: str, proxy: str | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Andaaz Se recipe reader)"})
    handlers = [urllib.request.ProxyHandler({"http": proxy, "https": proxy})] if proxy else []
    with urllib.request.build_opener(*handlers).open(req, timeout=15) as resp:
        return resp.read(MAX_CAPTION_BYTES)


def _oembed_info(video_id: str, fetch: Any) -> dict:
    """Title, channel and thumbnail from YouTube's public oEmbed endpoint (no captions, no description)."""
    url = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(canonical_url(video_id), safe="")
    try:
        data = json.loads(fetch(url))
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 401, 403, 404):
            raise VideoUnavailable(
                "VIDEO_REMOVED", "We couldn't find that video. It may be private or removed, or the link may be incomplete."
            ) from exc
        raise
    return {
        "title": data.get("title"),
        "channel": data.get("author_name"),
        "thumbnail": f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
        "description": "",
    }


_ISO_DURATION = re.compile(r"^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$")


def _iso_seconds(value: str | None) -> int | None:
    m = _ISO_DURATION.match(value or "")
    if not m:
        return None
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s or None


def _data_api_info(video_id: str, key: str, fetch: Any) -> dict:
    """Title, channel, description and duration from the YouTube Data API v3 (works from cloud servers)."""
    query = urllib.parse.urlencode({"part": "snippet,contentDetails", "id": video_id, "key": key})
    data = json.loads(fetch("https://www.googleapis.com/youtube/v3/videos?" + query))
    items = data.get("items") or []
    if not items:
        raise VideoUnavailable(
            "VIDEO_REMOVED", "We couldn't find that video. It may be private or removed, or the link may be incomplete."
        )
    snippet = items[0].get("snippet") or {}
    details = items[0].get("contentDetails") or {}
    thumbs = snippet.get("thumbnails") or {}
    best = next((thumbs[k]["url"] for k in ("maxres", "standard", "high", "medium", "default") if k in thumbs), None)
    live = snippet.get("liveBroadcastContent")
    return {
        "title": snippet.get("title"),
        "channel": snippet.get("channelTitle"),
        "description": snippet.get("description") or "",
        "thumbnail": best,
        "duration": _iso_seconds(details.get("duration")),
        "language": snippet.get("defaultAudioLanguage") or snippet.get("defaultLanguage"),
        "live_status": {"live": "is_live", "upcoming": "is_upcoming"}.get(live),
        "_age_restricted": (details.get("contentRating") or {}).get("ytRating") == "ytAgeRestricted",
    }


def youtube_available() -> bool:
    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        return False
    return True
