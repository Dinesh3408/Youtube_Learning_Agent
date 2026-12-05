"""Observability: LangSmith tracing, per-node logging, latency and trace capture."""

import functools
import os
import time
from collections.abc import Callable
from typing import Any

from langsmith import traceable

from config.settings import get_settings
from models.state import TraceEntry, WorkflowState
from utils.logger import get_logger

logger = get_logger("observability")

APP_TAG = "youtube-learning-agent"


def configure_observability() -> bool:
    """Export LangSmith settings to the environment. Returns True when tracing is active.

    LangChain, LangGraph and ``langsmith.traceable`` all read ``LANGSMITH_*`` variables
    from ``os.environ``, so nothing else is needed to get full graph + LLM traces.
    """
    settings = get_settings()
    api_key = settings.langsmith_api_key.get_secret_value().strip()
    if settings.langsmith_tracing and api_key:
        os.environ["LANGSMITH_TRACING"] = "true"
        os.environ["LANGSMITH_API_KEY"] = api_key
        os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project
        os.environ["LANGSMITH_ENDPOINT"] = settings.langsmith_endpoint
        logger.info("LangSmith tracing enabled (project=%s)", settings.langsmith_project)
        return True
    if settings.langsmith_tracing:
        logger.warning("LANGSMITH_TRACING is true but LANGSMITH_API_KEY is missing; disabled")
    os.environ["LANGSMITH_TRACING"] = "false"
    return False


def build_run_config(topic: str, force_refresh: bool = False) -> dict[str, Any]:
    """Run-level config so each workflow run is searchable in LangSmith."""
    settings = get_settings()
    return {
        "run_name": "youtube_learning_agent",
        "tags": [APP_TAG, f"model:{settings.gemini_model}"],
        "metadata": {"topic": topic, "force_refresh": force_refresh},
        "recursion_limit": 50,
    }


def instrumented(name: str, run_type: str = "chain") -> Callable:
    """Decorator for graph nodes.

    * creates a LangSmith span named ``name`` (no-op when tracing is off)
    * logs start, latency and failures
    * converts unexpected exceptions into ``fatal_error`` so the graph can route to
      ``handle_failure`` instead of crashing
    * appends a :class:`TraceEntry` to ``execution_trace``
    """

    def decorator(fn: Callable[[WorkflowState], dict[str, Any] | None]) -> Callable:
        @traceable(name=name, run_type=run_type, tags=[APP_TAG, name])
        def traced(state: WorkflowState) -> dict[str, Any]:
            started = time.perf_counter()
            logger.info("▶ node=%s started", name)
            status, detail = "ok", ""
            try:
                update = dict(fn(state) or {})
            except Exception as exc:
                logger.exception("✖ node=%s failed", name)
                message = f"{name} failed: {exc}"
                update = {"errors": [*state.errors, message], "fatal_error": message}
                status, detail = "error", str(exc)
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            logger.info("■ node=%s finished status=%s latency_ms=%d", name, status, elapsed_ms)
            entry = TraceEntry(node=name, status=status, duration_ms=elapsed_ms, detail=detail)
            update["execution_trace"] = [*state.execution_trace, entry]
            return update

        @functools.wraps(fn)
        def wrapper(state: WorkflowState) -> dict[str, Any]:
            return traced(state)

        return wrapper

    return decorator
