"""Small, dependency-free helper functions."""

import html
import re
from collections.abc import Iterable, Mapping
from typing import Any

from models.schemas import VideoInfo

_NOISE = re.compile(
    r"\[(?:music|applause|laughter|cheering|inaudible|silence|__)[^\]]*\]"
    r"|\((?:music|applause|laughter)\)",
    re.IGNORECASE,
)
_DURATION = re.compile(r"^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$")


def normalize_topic(topic: str) -> str:
    """Trim and collapse whitespace while keeping the user's casing."""
    return re.sub(r"\s+", " ", topic or "").strip()


def topic_key(topic: str) -> str:
    """Case-insensitive key used for memory lookups."""
    return normalize_topic(topic).casefold()


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.casefold()).strip("-")
    return slug or "topic"


def clean_transcript(text: str) -> str:
    """Remove sound-effect tags, speaker markers and redundant whitespace."""
    text = html.unescape(text or "")
    text = _NOISE.sub(" ", text)
    text = re.sub(r">>+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars].rsplit(" ", 1)[0]
    return f"{cut} …[truncated]"


def parse_iso8601_duration(value: str) -> str:
    """Convert a YouTube ISO-8601 duration (PT1H2M3S) into ``1:02:03``."""
    match = _DURATION.match(value or "")
    if not match:
        return ""
    days, hours, minutes, seconds = (int(g) if g else 0 for g in match.groups())
    hours += days * 24
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


def format_views(views: int | None) -> str:
    if views is None:
        return "n/a"
    for threshold, suffix in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if views >= threshold:
            return f"{views / threshold:.1f}{suffix}"
    return str(views)


def combine_transcripts(
    videos: Iterable[VideoInfo], transcripts: Mapping[str, str], max_chars_per_video: int
) -> str:
    """Merge per-video transcripts into one labelled block of text."""
    parts = []
    for index, video in enumerate(videos, start=1):
        text = transcripts.get(video.video_id)
        if text:
            header = f"### Video {index}: {video.title} (channel: {video.channel})"
            parts.append(f"{header}\n{truncate(text, max_chars_per_video)}")
    return "\n\n".join(parts)


def combine_descriptions(videos: Iterable[VideoInfo], max_chars_per_video: int) -> str:
    """Fallback source material when no transcript could be retrieved."""
    parts = []
    for index, video in enumerate(videos, start=1):
        if video.description.strip():
            header = f"### Video {index}: {video.title} (channel: {video.channel})"
            parts.append(f"{header}\n{truncate(video.description.strip(), max_chars_per_video)}")
    return "\n\n".join(parts)


def content_to_text(content: Any) -> str:
    """Normalise a LangChain message ``content`` (str or list of blocks) to plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks = []
        for block in content:
            if isinstance(block, str):
                chunks.append(block)
            elif isinstance(block, dict) and block.get("type", "text") == "text":
                chunks.append(str(block.get("text", "")))
        return "".join(chunks)
    return str(content)
