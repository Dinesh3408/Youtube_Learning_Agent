import pytest

from agents import base
from agents.base import LLMError, run_structured
from agents.planner_agent import create_plan, default_plan
from agents.quiz_agent import quiz_node
from agents.summarizer_agent import summarizer_node
from models.schemas import Plan
from models.state import WorkflowState
from tests.conftest import FakeLLM, make_quiz, make_roadmap, make_summary


def test_planner_uses_llm(fake_llm):
    plan = create_plan("Kubernetes", ["Docker"])
    assert plan.search_query == "kubernetes tutorial"


def test_planner_falls_back_when_llm_fails(monkeypatch):
    monkeypatch.setattr(base, "get_llm", lambda: FakeLLM(fail_on={"Plan"}))
    plan = create_plan("Kubernetes")
    assert plan == default_plan("Kubernetes")


def test_planner_repairs_blank_query(monkeypatch):
    class Blank(FakeLLM):
        def with_structured_output(self, schema):
            outer = self

            class S:
                def invoke(self, messages):
                    return Plan(search_query="  ")

            outer.calls.append("Plan")
            return S()

    monkeypatch.setattr(base, "get_llm", lambda: Blank())
    assert "Go" in create_plan("Go").search_query


def test_run_structured_retries_then_raises(monkeypatch):
    llm = FakeLLM(fail_on={"Plan"})
    monkeypatch.setattr(base, "get_llm", lambda: llm)
    with pytest.raises(LLMError, match="after 2 attempts"):
        run_structured(Plan, "sys", "hi {x}", x="1")
    assert llm.calls.count("Plan") == 2


def test_run_structured_missing_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    from config.settings import get_settings

    get_settings.cache_clear()
    with pytest.raises(LLMError, match="GEMINI_API_KEY"):
        run_structured(Plan, "sys", "hi")


def test_summarizer_with_transcripts_notes_missing(fake_llm, sample_videos):
    state = WorkflowState(topic="k8s", videos=sample_videos, transcripts={"vid1": "text"})
    update = summarizer_node(state)
    assert update["transcript_source"] == "transcripts"
    assert any("2 of 3" in w for w in update["warnings"])


def test_summarizer_falls_back_to_descriptions(fake_llm, sample_videos):
    update = summarizer_node(WorkflowState(topic="k8s", videos=sample_videos))
    assert update["transcript_source"] == "descriptions"
    assert update["summary"].executive_summary


def test_quiz_trims_and_warns(monkeypatch):
    monkeypatch.setattr(base, "get_llm", lambda: FakeLLM(quiz_size=12))
    state = WorkflowState(topic="k8s", summary=make_summary(), roadmap=make_roadmap())
    assert len(quiz_node(state)["quiz"].questions) == 10

    monkeypatch.setattr(base, "get_llm", lambda: FakeLLM(quiz_size=7))
    update = quiz_node(state)
    assert len(update["quiz"].questions) == 7 and "7 of 10" in update["warnings"][0]
    assert len(make_quiz().questions) == 10
