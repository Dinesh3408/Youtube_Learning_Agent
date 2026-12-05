import pytest

from agents import base
from graph.workflow import build_workflow, run_workflow
from memory.store import get_memory_store
from tests.conftest import FakeLLM
from tools.transcript_fetcher import (
    STATUS_OK,
    STATUS_TRANSIENT,
    STATUS_UNAVAILABLE,
    TranscriptResult,
)
from tools.youtube_search import YouTubeSearchError


def trace(state):
    return [t.node for t in state.execution_trace]


def ok(vid):
    return TranscriptResult(vid, STATUS_OK, text=f"transcript of {vid}")


@pytest.fixture
def pipeline(monkeypatch, fake_llm, sample_videos):
    """Search + transcripts succeed; individual tests override pieces."""
    monkeypatch.setattr("graph.nodes.search_youtube", lambda topic, query=None: sample_videos)
    monkeypatch.setattr("graph.nodes.fetch_transcript", ok)
    return fake_llm


def test_graph_compiles_with_expected_nodes():
    nodes = set(build_workflow().get_graph().nodes)
    assert {"memory_load", "retry_transcripts", "handle_failure", "memory_save"} <= nodes


def test_happy_path(pipeline):
    state = run_workflow("Kubernetes")
    assert state.completed and not state.fatal_error
    assert trace(state) == [
        "memory_load", "planner_agent", "youtube_search", "transcript_fetch",
        "summarizer_agent", "roadmap_agent", "quiz_agent", "study_guide_agent", "memory_save",
    ]
    assert len(state.quiz.questions) == 10
    assert [lvl.level for lvl in state.roadmap.levels][0] == "Beginner"
    assert state.study_guide.startswith("# Guide")
    assert state.transcript_source == "transcripts"
    assert get_memory_store().get_topic("kubernetes", 7)["study_guide"]


def test_second_run_is_served_from_memory(pipeline):
    run_workflow("Kubernetes")
    calls_before = len(pipeline.calls)
    state = run_workflow("kubernetes")
    assert state.cache_hit and state.completed
    assert trace(state) == ["memory_load"]
    assert len(pipeline.calls) == calls_before  # no LLM work
    assert state.study_guide and state.quiz and len(state.videos) == 3


def test_force_refresh_bypasses_cache(pipeline):
    run_workflow("Kubernetes")
    state = run_workflow("Kubernetes", force_refresh=True)
    assert not state.cache_hit and "planner_agent" in trace(state)


def test_memory_remembers_past_topics(pipeline):
    run_workflow("Docker")
    state = run_workflow("Kubernetes")
    assert state.past_topics == ["Docker"]


def test_corrupt_cache_entry_is_ignored(pipeline):
    get_memory_store().save_topic("Kubernetes", {"study_guide": "x", "videos": [{"bad": 1}]})
    state = run_workflow("Kubernetes")
    assert not state.cache_hit and state.completed


def test_transient_failure_goes_through_retry_node(monkeypatch, pipeline):
    attempts = {"vid2": 0}

    def flaky(vid):
        if vid == "vid2":
            attempts["vid2"] += 1
            if attempts["vid2"] == 1:
                return TranscriptResult(vid, STATUS_TRANSIENT, error="blocked")
        return ok(vid)

    monkeypatch.setattr("graph.nodes.fetch_transcript", flaky)
    state = run_workflow("Kubernetes")
    assert state.retry_count == 1
    assert set(state.transcripts) == {"vid1", "vid2", "vid3"}
    nodes = trace(state)
    assert nodes.count("transcript_fetch") == 2 and "retry_transcripts" in nodes
    assert not state.warnings


def test_retry_budget_is_bounded_and_run_degrades(monkeypatch, pipeline):
    def always_blocked(vid):
        if vid == "vid3":
            return TranscriptResult(vid, STATUS_TRANSIENT, error="blocked")
        return ok(vid)

    monkeypatch.setattr("graph.nodes.fetch_transcript", always_blocked)
    state = run_workflow("Kubernetes")
    assert state.retry_count == 2 and state.completed
    assert set(state.transcripts) == {"vid1", "vid2"}
    assert any("1 of 3" in w for w in state.warnings)


def test_permanent_failures_are_not_retried(monkeypatch, pipeline):
    monkeypatch.setattr(
        "graph.nodes.fetch_transcript",
        lambda vid: TranscriptResult(vid, STATUS_UNAVAILABLE, error="disabled"),
    )
    state = run_workflow("Kubernetes")
    assert state.retry_count == 0 and "retry_transcripts" not in trace(state)
    assert state.transcript_source == "descriptions" and state.completed


def test_no_transcripts_and_no_descriptions_fails(monkeypatch, pipeline, sample_videos):
    for video in sample_videos:
        video.description = ""
    monkeypatch.setattr(
        "graph.nodes.fetch_transcript", lambda vid: TranscriptResult(vid, STATUS_UNAVAILABLE)
    )
    state = run_workflow("Kubernetes")
    assert not state.completed and state.fatal_error
    assert trace(state)[-1] == "handle_failure" and "summarizer_agent" not in trace(state)


def test_search_failure_routes_to_failure_handler(monkeypatch, pipeline):
    def broken(topic, query=None):
        raise YouTubeSearchError("quota exceeded")

    monkeypatch.setattr("graph.nodes.search_youtube", broken)
    state = run_workflow("Kubernetes")
    assert "quota exceeded" in state.fatal_error
    assert trace(state) == ["memory_load", "planner_agent", "youtube_search", "handle_failure"]


def test_no_results_routes_to_failure_handler(monkeypatch, pipeline):
    monkeypatch.setattr("graph.nodes.search_youtube", lambda topic, query=None: [])
    state = run_workflow("Obscure topic")
    assert "No YouTube videos found" in state.fatal_error


def test_blank_topic_fails_fast(pipeline):
    state = run_workflow("   ")
    assert state.fatal_error and trace(state) == ["memory_load", "handle_failure"]


def test_quiz_is_skipped_when_plan_says_so(monkeypatch, pipeline):
    monkeypatch.setattr(base, "get_llm", lambda: FakeLLM(include_quiz=False))
    state = run_workflow("Kubernetes")
    assert state.quiz is None and "quiz_agent" not in trace(state) and state.completed


def test_llm_failure_mid_pipeline_routes_to_failure_handler(monkeypatch, pipeline):
    monkeypatch.setattr(base, "get_llm", lambda: FakeLLM(fail_on={"Summary"}))
    state = run_workflow("Kubernetes")
    assert not state.completed and "summarizer_agent failed" in state.fatal_error
    assert trace(state)[-1] == "handle_failure" and "roadmap_agent" not in trace(state)


def test_progress_callback_receives_each_node(pipeline):
    seen = []
    run_workflow("Kubernetes", on_update=lambda node, update: seen.append(node))
    assert seen[0] == "memory_load" and seen[-1] == "memory_save" and len(seen) == 9
