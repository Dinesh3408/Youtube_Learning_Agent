"""Conditional-routing functions. Each returns a key that ``workflow.py`` maps to a node."""

from config.settings import get_settings
from models.state import WorkflowState


def route_after_memory(state: WorkflowState) -> str:
    if state.fatal_error:
        return "fail"
    return "cache_hit" if state.cache_hit else "planner"


def route_on_error(state: WorkflowState) -> str:
    """Generic guard: continue unless a node reported a fatal error."""
    return "fail" if state.fatal_error else "continue"


def route_after_search(state: WorkflowState) -> str:
    return "fail" if state.fatal_error or not state.videos else "transcripts"


def has_fallback_content(state: WorkflowState) -> bool:
    return any(v.description.strip() for v in state.videos)


def route_after_transcripts(state: WorkflowState) -> str:
    """retry -> loop; summarize -> continue (possibly degraded); fail -> nothing to work with."""
    if state.fatal_error:
        return "fail"
    if state.retryable_ids and state.retry_count < get_settings().max_transcript_retries:
        return "retry"
    if state.transcripts or has_fallback_content(state):
        return "summarize"
    return "fail"


def route_after_roadmap(state: WorkflowState) -> str:
    if state.fatal_error:
        return "fail"
    if state.plan is not None and not state.plan.include_quiz:
        return "study_guide"
    return "quiz"
