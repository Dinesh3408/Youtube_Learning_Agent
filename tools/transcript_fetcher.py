"""Transcript retrieval with classification of permanent vs. transient failures."""

import time
from dataclasses import dataclass

from youtube_transcript_api import (
    NoTranscriptFound,
    TranscriptsDisabled,
    VideoUnavailable,
    YouTubeTranscriptApi,
)

from config.settings import get_settings
from utils.helpers import clean_transcript
from utils.logger import get_logger

logger = get_logger("transcript_fetcher")

PREFERRED_LANGUAGES = ("en", "en-US", "en-GB")

STATUS_OK = "ok"
STATUS_UNAVAILABLE = "unavailable"  # permanent: retrying will not help
STATUS_TRANSIENT = "transient_error"  # blocked / network / rate limit: worth retrying


@dataclass
class TranscriptResult:
    video_id: str
    status: str
    text: str = ""
    error: str = ""


def fetch_transcript(video_id: str) -> TranscriptResult:
    """Fetch and clean one transcript. Retries transient errors a few times in-call."""
    settings = get_settings()
    attempts = max(1, settings.transcript_attempts_per_call)
    last_error = ""
    for attempt in range(1, attempts + 1):
        started = time.perf_counter()
        try:
            fetched = YouTubeTranscriptApi().fetch(video_id, languages=list(PREFERRED_LANGUAGES))
            snippets = fetched.to_raw_data()
            text = clean_transcript(" ".join(item["text"] for item in snippets))
        except (TranscriptsDisabled, NoTranscriptFound, VideoUnavailable) as exc:
            logger.info("Transcript unavailable for %s: %s", video_id, type(exc).__name__)
            return TranscriptResult(video_id, STATUS_UNAVAILABLE, error=type(exc).__name__)
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"[:300]
            logger.warning(
                "Transcript fetch failed for %s (attempt %d/%d): %s",
                video_id, attempt, attempts, last_error,
            )
            if attempt < attempts:
                time.sleep(settings.retry_backoff_seconds * attempt)
            continue
        latency = (time.perf_counter() - started) * 1000
        if not text:
            return TranscriptResult(video_id, STATUS_UNAVAILABLE, error="empty transcript")
        logger.info("Transcript fetched for %s (%d chars, %.0f ms)", video_id, len(text), latency)
        return TranscriptResult(video_id, STATUS_OK, text=text)
    return TranscriptResult(video_id, STATUS_TRANSIENT, error=last_error)
