"""Non-LLM graph nodes: memory, tools, retry and failure handling."""

import time

from config.settings import get_settings
from memory.store import get_memory_store
from models.schemas import Plan, QuizSet, Roadmap, Summary, VideoInfo
from models.state import WorkflowState
from tools.transcript_fetcher import STATUS_OK, STATUS_UNAVAILABLE, fetch_transcript
from tools.youtube_search import YouTubeSearchError, search_youtube
from utils.helpers import normalize_topic
from utils.logger import get_logger
from utils.observability import instrumented

logger = get_logger("nodes")

_RESULT_MODELS = {
    "plan": Plan,
    "summary": Summary,
    "roadmap": Roadmap,
    "quiz": QuizSet,
}


def _restore_cached(payload: dict) -> dict:
    """Rebuild typed objects from a cached payload (raises on schema drift)."""
    restored: dict = {
        "videos": [VideoInfo.model_validate(v) for v in payload.get("videos", [])],
        "transcripts": {},
        "transcript_source": payload.get("transcript_source", ""),
        "study_guide": payload["study_guide"],
    }
    for name, model in _RESULT_MODELS.items():
        if payload.get(name) is not None:
            restored[name] = model.model_validate(payload[name])
    return restored


@instrumented("memory_load")
def memory_load_node(state: WorkflowState) -> dict:
    """Memory node (read side): normalise the topic, load history and check the cache."""
    topic = normalize_topic(state.topic)
    if not topic:
        return {"topic": topic, "fatal_error": "Please enter a topic."}

    settings = get_settings()
    store = get_memory_store()
    past = [t for t in store.recent_topics(6) if t.casefold() != topic.casefold()][:5]
    update: dict = {"topic": topic, "past_topics": past}

    if state.force_refresh:
        logger.info("Cache bypassed for '%s' (force_refresh)", topic)
        return update

    cached = store.get_topic(topic, settings.memory_ttl_days)
    if cached:
        try:
            update.update(_restore_cached(cached))
        except Exception as exc:  # stale/invalid cache must never break a run
            logger.warning("Ignoring invalid cache entry for '%s': %s", topic, exc)
        else:
            update.update(cache_hit=True, completed=True)
    return update


@instrumented("youtube_search", run_type="tool")
def youtube_search_node(state: WorkflowState) -> dict:
    query = state.plan.search_query if state.plan else None
    try:
        videos = search_youtube(state.topic, query=query)
    except YouTubeSearchError as exc:
        message = f"YouTube search failed: {exc}"
        logger.error(message)
        return {"videos": [], "errors": [*state.errors, message], "fatal_error": message}
    if not videos:
        return {"videos": [], "fatal_error": f"No YouTube videos found for '{state.topic}'."}
    return {"videos": videos}


@instrumented("transcript_fetch", run_type="tool")
def transcript_fetch_node(state: WorkflowState) -> dict:
    """Fetch transcripts for videos that have neither succeeded nor failed permanently."""
    transcripts = dict(state.transcripts)
    unavailable = list(state.unavailable_ids)
    retryable: list[str] = []
    for video in state.videos:
        vid = video.video_id
        if vid in transcripts or vid in unavailable:
            continue
        result = fetch_transcript(vid)
        if result.status == STATUS_OK:
            transcripts[vid] = result.text
        elif result.status == STATUS_UNAVAILABLE:
            unavailable.append(vid)
        else:
            retryable.append(vid)
    logger.info(
        "Transcripts: %d ok, %d unavailable, %d retryable",
        len(transcripts), len(unavailable), len(retryable),
    )
    return {"transcripts": transcripts, "unavailable_ids": unavailable, "retryable_ids": retryable}


@instrumented("retry_transcripts")
def retry_transcripts_node(state: WorkflowState) -> dict:
    """Retry node: back off exponentially, then loop back to ``transcript_fetch``."""
    attempt = state.retry_count + 1
    delay = get_settings().retry_backoff_seconds * (2 ** (attempt - 1))
    logger.warning(
        "Transcript retry %d: %d video(s) pending, backing off %.1fs",
        attempt, len(state.retryable_ids), delay,
    )
    if delay > 0:
        time.sleep(delay)
    return {"retry_count": attempt}


@instrumented("memory_save")
def memory_save_node(state: WorkflowState) -> dict:
    """Memory node (write side): persist the finished learning pack."""
    update: dict = {"completed": True}
    if not state.study_guide:
        return update
    payload = {
        "plan": state.plan.model_dump(mode="json") if state.plan else None,
        "videos": [v.model_dump(mode="json") for v in state.videos],
        "transcript_source": state.transcript_source,
        "summary": state.summary.model_dump(mode="json") if state.summary else None,
        "roadmap": state.roadmap.model_dump(mode="json") if state.roadmap else None,
        "quiz": state.quiz.model_dump(mode="json") if state.quiz else None,
        "study_guide": state.study_guide,
    }
    try:
        get_memory_store().save_topic(state.topic, payload)
    except OSError as exc:  # results are still valid; just not cached
        logger.error("Could not save memory: %s", exc)
        update["warnings"] = [*state.warnings, f"Result could not be cached: {exc}"]
    return update


@instrumented("handle_failure")
def handle_failure_node(state: WorkflowState) -> dict:
    """Terminal node for unrecoverable errors."""
    message = state.fatal_error or "No transcripts or descriptions were available for these videos."
    logger.error("Workflow ended with failure: %s", message)
    return {"fatal_error": message, "completed": False}
