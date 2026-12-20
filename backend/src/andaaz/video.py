"""Cooking videos (YouTube) as a recipe source: link parsing, caption assembly, description parsing.

We never download the video. We read what YouTube already publishes as text:
- the captions (the creator's own, else YouTube's auto-generated ones in the video's language);
- the description, which for cooking channels often holds the exact ingredient list.
That text then goes through the same extraction and honesty rules as a voice recording.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

from pydantic import BaseModel, Field

MAX_VIDEO_SECONDS = 60 * 60
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtube-nocookie.com",
             "www.youtube-nocookie.com"}


class VideoInfo(BaseModel):
    """What we know about a video before reading it; shown so the person can confirm it's the right one."""

    video_id: str
    url: str
    title: str
    channel: str | None = None
    duration_seconds: int | None = None
    thumbnail_url: str | None = None
    caption_language: str | None = Field(default=None, description="Language of the captions we'll read, e.g. 'en-IN'.")
    caption_kind: str | None = Field(default=None, description="'creator' (uploaded by the channel) or 'auto' (YouTube speech recognition).")
    has_ingredient_list: bool = Field(default=False, description="The description contains a written ingredient list.")
    usable: bool = True
    problem: str | None = Field(default=None, description="Why we can't make a recipe from it, if so.")
    can_paste: bool = Field(default=True, description="The person may paste the recipe text from the video instead.")


class VideoContent(BaseModel):
    info: VideoInfo
    captions: str = ""
    recipe_text: str = Field(default="", description="The recipe-relevant part of the description.")


class VideoUnavailable(Exception):
    """The video can't be used. ``message`` is safe to show."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def parse_video_id(url: str) -> str | None:
    """Video id from any common YouTube link form (watch, youtu.be, shorts, embed, live, mobile, music)."""
    url = (url or "").strip()
    if VIDEO_ID.match(url):
        return url
    if not re.match(r"^https?://", url, re.IGNORECASE):
        url = "https://" + url
    try:
        parts = urlparse(url)
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    path = parts.path
    candidate = None
    if host in ("youtu.be", "www.youtu.be"):
        candidate = path.lstrip("/").split("/")[0]
    elif host in _YT_HOSTS:
        if path == "/watch":
            candidate = (parse_qs(parts.query).get("v") or [None])[0]
        else:
            m = re.match(r"^/(?:shorts|embed|live|v|e)/([^/?#]+)", path)
            candidate = m.group(1) if m else None
    return candidate if candidate and VIDEO_ID.match(candidate) else None


def canonical_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def short_title(title: str) -> str:
    """'Aloo Gobhi Curry | Homestyle Aloo Gobhi Recipe | Kunal Kapur' -> 'Aloo Gobhi Curry'."""
    head = re.split(r"\s+[|•#]\s*|\s+[-–—]\s+|\s*#", title, maxsplit=1)[0].strip()
    head = re.sub(r"\s*\((?:recipe|full recipe|easy recipe)\)\s*$", "", head, flags=re.IGNORECASE)
    return (head or title).strip()[:160]


# ---------------------------------------------------------------- captions

def assemble_captions(events: list[dict], pause_ms: int = 1500, max_line: int = 180) -> str:
    """Caption events (YouTube json3) -> readable lines.

    Creator captions are usually one sentence per event. Auto-captions have no punctuation, so lines are
    broken at pauses in speech; that gives the extractor sentence-like units to work with.
    """
    lines: list[str] = []
    current = ""
    last_end = None
    for event in events:
        segs = event.get("segs")
        if not segs:
            continue
        text = "".join(s.get("utf8", "") for s in segs).replace("\n", " ").strip()
        text = re.sub(r"\[(?:music|applause|laughter|संगीत)\]", "", text, flags=re.IGNORECASE).strip()
        if not text:
            continue
        start = int(event.get("tStartMs", 0))
        gap = start - last_end if last_end is not None else 0
        if current and (gap > pause_ms or len(current) > max_line or current.endswith((".", "?", "!", "।"))):
            lines.append(current)
            current = ""
        current = f"{current} {text}".strip() if current else text
        last_end = start + int(event.get("dDurationMs", 0))
    if current:
        lines.append(current)
    # Collapse the duplicate lines rolling auto-captions sometimes produce.
    out: list[str] = []
    for line in lines:
        if not out or out[-1] != line:
            out.append(line)
    return "\n".join(out)


def pick_caption_track(subtitles: dict, automatic: dict, video_language: str | None) -> tuple[str, str] | None:
    """(language code, 'creator'|'auto') of the best track: creator captions in Hindi/English first,
    then auto-captions in the video's own language, then English auto-captions."""
    def has_json3(tracks) -> bool:
        return any(t.get("ext") == "json3" for t in tracks or [])

    preferred = ("en", "hi")
    for lang, tracks in subtitles.items():
        if lang.split("-")[0] in preferred and has_json3(tracks):
            return lang, "creator"
    if subtitles:
        lang = next((l for l, t in subtitles.items() if has_json3(t)), None)
        if lang:
            return lang, "creator"
    # Auto-captions only in a language we support: YouTube's speech recognition "hears" Polish or Korean in
    # music-only cooking videos, and those captions are noise that would become a wrong recipe.
    from andaaz.languages import BY_CODE

    # Plain "hi"/"en" auto tracks are YouTube's machine translation of the "-orig" track when one exists.
    base = (video_language or "").split("-")[0]
    has_orig = any(k.endswith("-orig") for k in automatic)
    candidates = ((f"{base}-orig",) + (() if has_orig else (base,))) if base in BY_CODE else ()
    fallbacks = ("hi-orig", "en-orig") if has_orig else ("hi-orig", "en-orig", "hi", "en")
    for lang in (*candidates, *fallbacks):
        if lang and has_json3(automatic.get(lang)):
            return lang, "auto"
    return None


# ---------------------------------------------------------------- description

_INGREDIENT_HEADER = re.compile(r"^\W*(?:ingredients?|saamagri|samagri|सामग्री)\b.*$", re.IGNORECASE)
_METHOD_HEADER = re.compile(r"^\W*(?:method|instructions?|directions|steps|vidhi|विधि|how to make)\b.*$", re.IGNORECASE)
_NOISE = re.compile(r"https?://|#\w|subscribe|follow\s|instagram|facebook|twitter|cookware|amazon|affiliate|^-{4,}|^={4,}",
                    re.IGNORECASE)


def recipe_section(description: str, limit: int = 4000) -> tuple[str, bool]:
    """The recipe-relevant part of a description, and whether it has an ingredient list.

    Takes the block under an 'Ingredients' heading (and a 'Method' block if present); drops links, hashtags
    and sponsor lines. Without headings, returns the first paragraph or two.
    """
    lines = [l.rstrip() for l in (description or "").replace("\r", "").split("\n")]
    keep: list[str] = []
    in_block = False
    blanks = 0
    found_list = False
    for line in lines:
        stripped = line.strip()
        if _INGREDIENT_HEADER.match(stripped) or _METHOD_HEADER.match(stripped):
            in_block = True
            found_list = found_list or bool(_INGREDIENT_HEADER.match(stripped))
            keep.append(stripped)
            blanks = 0
            continue
        if not in_block:
            continue
        if not stripped:
            blanks += 1
            if blanks >= 2 or (keep and _NOISE.search(keep[-1] or "")):
                in_block = False
            keep.append("")
            continue
        blanks = 0
        if _NOISE.search(stripped):
            in_block = False
            continue
        keep.append(stripped)
    text = "\n".join(keep).strip()
    if not text:
        paragraphs = [p.strip() for p in (description or "").split("\n\n") if p.strip() and not _NOISE.search(p)]
        text = "\n\n".join(paragraphs[:2])
    return text[:limit], found_list


def combined_text(content: VideoContent) -> str:
    """The text the extractor reads (and quotes from) for a video recipe."""
    parts = []
    if content.recipe_text:
        parts.append("From the video description:\n" + content.recipe_text)
    if content.captions:
        parts.append("What the video says:\n" + content.captions)
    return "\n\n".join(parts)
