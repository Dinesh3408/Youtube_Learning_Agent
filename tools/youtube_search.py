"""YouTube Data API v3 integration: search + metadata enrichment."""

import time
from typing import Any

import requests

from config.settings import get_settings
from models.schemas import VideoInfo
from utils.helpers import parse_iso8601_duration
from utils.logger import get_logger

logger = get_logger("youtube_search")

SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"


class YouTubeSearchError(RuntimeError):
    """Raised for any YouTube API failure, with a message that is safe to show to users."""


def _describe_error(response: requests.Response) -> str:
    try:
        message = response.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        message = response.text[:200]
    return f"YouTube API error {response.status_code}: {message}"


def _get_json(url: str, params: dict[str, Any]) -> dict[str, Any]:
    """GET with timeout and retries on network errors, 429 and 5xx. Never logs the API key."""
    settings = get_settings()
    attempts = max(1, settings.http_max_attempts)
    last_error = "unknown error"
    for attempt in range(1, attempts + 1):
        started = time.perf_counter()
        try:
            response = requests.get(url, params=params, timeout=settings.http_timeout_seconds)
        except requests.RequestException as exc:
            last_error = type(exc).__name__
            logger.warning("YouTube request failed (attempt %d/%d): %s", attempt, attempts, exc)
        else:
            latency = (time.perf_counter() - started) * 1000
            endpoint = url.rsplit("/", 1)[-1]
            logger.info("YouTube API %s -> %d (%.0f ms)", endpoint, response.status_code, latency)
            if response.status_code == 200:
                return response.json()
            if response.status_code != 429 and response.status_code < 500:
                raise YouTubeSearchError(_describe_error(response))
            last_error = f"HTTP {response.status_code}"
        if attempt < attempts:
            time.sleep(settings.retry_backoff_seconds * attempt)
    raise YouTubeSearchError(f"YouTube API unavailable after {attempts} attempts ({last_error})")


def search_youtube(
    topic: str, query: str | None = None, max_results: int | None = None
) -> list[VideoInfo]:
    """Return the top educational videos for ``topic`` (default: 5), enriched with metadata."""
    settings = get_settings()
    if not settings.has_youtube_key:
        raise YouTubeSearchError("YOUTUBE_API_KEY is not configured")
    limit = max_results or settings.max_videos
    api_key = settings.youtube_api_key.get_secret_value()
    search_query = (query or f"{topic} tutorial").strip()
    if not search_query:
        raise YouTubeSearchError("Search query is empty")

    found = _get_json(
        SEARCH_URL,
        {
            "part": "snippet",
            "q": search_query,
            "type": "video",
            "maxResults": limit,
            "order": "relevance",
            "safeSearch": "strict",
            "relevanceLanguage": "en",
            "key": api_key,
        },
    )
    ordered_ids = [
        item["id"]["videoId"]
        for item in found.get("items", [])
        if item.get("id", {}).get("videoId")
    ][:limit]
    if not ordered_ids:
        logger.info("YouTube search returned no videos for '%s'", search_query)
        return []

    details = _get_json(
        VIDEOS_URL,
        {
            "part": "snippet,statistics,contentDetails",
            "id": ",".join(ordered_ids),
            "key": api_key,
        },
    )
    by_id = {item["id"]: item for item in details.get("items", [])}

    videos = []
    for video_id in ordered_ids:
        item = by_id.get(video_id)
        if not item:
            continue
        snippet = item.get("snippet", {})
        raw_views = item.get("statistics", {}).get("viewCount")
        videos.append(
            VideoInfo(
                video_id=video_id,
                title=snippet.get("title", "Untitled"),
                channel=snippet.get("channelTitle", "Unknown channel"),
                url=f"https://www.youtube.com/watch?v={video_id}",
                views=int(raw_views) if raw_views is not None else None,
                description=snippet.get("description", ""),
                duration=parse_iso8601_duration(item.get("contentDetails", {}).get("duration", "")),
                published_at=snippet.get("publishedAt", ""),
            )
        )
    logger.info("YouTube search '%s' -> %d videos", search_query, len(videos))
    return videos
