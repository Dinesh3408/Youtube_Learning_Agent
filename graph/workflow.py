"""LangGraph StateGraph definition with conditional routing, memory and retry nodes."""

from collections.abc import Callable
from functools import lru_cache
from typing import Any

from langgraph.graph import END, START, StateGraph

from agents.planner_agent import planner_node
from agents.quiz_agent import quiz_node
from agents.roadmap_agent import roadmap_node
from agents.study_guide_agent import study_guide_node
from agents.summarizer_agent import summarizer_node
from graph.nodes import (
    handle_failure_node,
    memory_load_node,
    memory_save_node,
    retry_transcripts_node,
    transcript_fetch_node,
    youtube_search_node,
)
from graph.routing import (
    route_after_memory,
    route_after_roadmap,
    route_after_search,
    route_after_transcripts,
    route_on_error,
)
from models.state import WorkflowState
from utils.logger import get_logger
from utils.observability import build_run_config, configure_observability

logger = get_logger("workflow")

NODE_LABELS = {
    "memory_load": "Memory: checking for saved results",
    "planner_agent": "Planner agent: building the execution plan",
    "youtube_search": "YouTube search: finding top videos",
    "transcript_fetch": "Transcript tool: fetching transcripts",
    "retry_transcripts": "Retry node: backing off before retrying transcripts",
    "summarizer_agent": "Summarization agent: summarizing content",
    "roadmap_agent": "Roadmap agent: designing the learning path",
    "quiz_agent": "Quiz agent: writing quiz questions",
    "study_guide_agent": "Study guide agent: composing the guide",
    "memory_save": "Memory: saving results",
    "handle_failure": "Failure handler",
}
EXPECTED_STEPS = 9  # nodes on the happy path, used for the progress bar


def _guarded(graph: StateGraph, source: str, target: str) -> None:
    graph.add_conditional_edges(
        source, route_on_error, {"continue": target, "fail": "handle_failure"}
    )


def build_workflow():
    """Compile the graph. See docs/architecture.md for the diagram."""
    graph = StateGraph(WorkflowState)

    graph.add_node("memory_load", memory_load_node)
    graph.add_node("planner_agent", planner_node)
    graph.add_node("youtube_search", youtube_search_node)
    graph.add_node("transcript_fetch", transcript_fetch_node)
    graph.add_node("retry_transcripts", retry_transcripts_node)
    graph.add_node("summarizer_agent", summarizer_node)
    graph.add_node("roadmap_agent", roadmap_node)
    graph.add_node("quiz_agent", quiz_node)
    graph.add_node("study_guide_agent", study_guide_node)
    graph.add_node("memory_save", memory_save_node)
    graph.add_node("handle_failure", handle_failure_node)

    graph.add_edge(START, "memory_load")
    graph.add_conditional_edges(
        "memory_load",
        route_after_memory,
        {"cache_hit": END, "planner": "planner_agent", "fail": "handle_failure"},
    )
    _guarded(graph, "planner_agent", "youtube_search")
    graph.add_conditional_edges(
        "youtube_search",
        route_after_search,
        {"transcripts": "transcript_fetch", "fail": "handle_failure"},
    )
    graph.add_conditional_edges(
        "transcript_fetch",
        route_after_transcripts,
        {
            "retry": "retry_transcripts",
            "summarize": "summarizer_agent",
            "fail": "handle_failure",
        },
    )
    graph.add_edge("retry_transcripts", "transcript_fetch")
    _guarded(graph, "summarizer_agent", "roadmap_agent")
    graph.add_conditional_edges(
        "roadmap_agent",
        route_after_roadmap,
        {"quiz": "quiz_agent", "study_guide": "study_guide_agent", "fail": "handle_failure"},
    )
    _guarded(graph, "quiz_agent", "study_guide_agent")
    _guarded(graph, "study_guide_agent", "memory_save")
    graph.add_edge("memory_save", END)
    graph.add_edge("handle_failure", END)

    return graph.compile()


@lru_cache
def get_workflow():
    return build_workflow()


def run_workflow(
    topic: str,
    force_refresh: bool = False,
    on_update: Callable[[str, dict[str, Any]], None] | None = None,
) -> WorkflowState:
    """Run the graph, streaming per-node updates to ``on_update`` and returning final state."""
    configure_observability()
    merged: dict[str, Any] = WorkflowState(topic=topic, force_refresh=force_refresh).model_dump()
    config = build_run_config(topic, force_refresh)
    for chunk in get_workflow().stream(merged, config=config, stream_mode="updates"):
        for node, update in chunk.items():
            update = update or {}
            merged.update(update)
            if on_update:
                on_update(node, update)
    return WorkflowState.model_validate(merged)
