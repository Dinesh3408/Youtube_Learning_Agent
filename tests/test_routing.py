from graph.routing import (
    route_after_memory,
    route_after_roadmap,
    route_after_search,
    route_after_transcripts,
    route_on_error,
)
from models.schemas import Plan
from models.state import WorkflowState


def state(**kw):
    return WorkflowState(topic="t", **kw)


def test_after_memory():
    assert route_after_memory(state()) == "planner"
    assert route_after_memory(state(cache_hit=True)) == "cache_hit"
    assert route_after_memory(state(fatal_error="x", cache_hit=True)) == "fail"


def test_on_error():
    assert route_on_error(state()) == "continue"
    assert route_on_error(state(fatal_error="x")) == "fail"


def test_after_search(sample_videos):
    assert route_after_search(state(videos=sample_videos)) == "transcripts"
    assert route_after_search(state()) == "fail"
    assert route_after_search(state(videos=sample_videos, fatal_error="x")) == "fail"


def test_after_transcripts_retries_while_budget_remains(sample_videos):
    s = state(
        videos=sample_videos, retryable_ids=["vid1"], retry_count=0, transcripts={"vid2": "t"}
    )
    assert route_after_transcripts(s) == "retry"
    s.retry_count = 2  # default max_transcript_retries
    assert route_after_transcripts(s) == "summarize"


def test_after_transcripts_fallbacks(sample_videos):
    assert route_after_transcripts(state(videos=sample_videos)) == "summarize"  # descriptions
    for v in sample_videos:
        v.description = ""
    assert route_after_transcripts(state(videos=sample_videos)) == "fail"
    with_transcript = state(videos=sample_videos, transcripts={"a": "t"})
    assert route_after_transcripts(with_transcript) == "summarize"
    assert route_after_transcripts(state(fatal_error="x")) == "fail"


def test_after_roadmap_skips_quiz_when_planned():
    plan = Plan(search_query="q", include_quiz=False)
    assert route_after_roadmap(state(plan=plan)) == "study_guide"
    assert route_after_roadmap(state(plan=Plan(search_query="q"))) == "quiz"
    assert route_after_roadmap(state()) == "quiz"
    assert route_after_roadmap(state(fatal_error="x")) == "fail"
