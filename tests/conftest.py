import os

os.environ["LANGSMITH_TRACING"] = "false"  # never send traces from tests

import pytest
from langchain_core.messages import AIMessage

from agents import base
from config.settings import get_settings
from memory.store import get_memory_store
from models.schemas import (
    InterviewQA,
    KeyConcept,
    Plan,
    QuizQuestion,
    QuizSet,
    Roadmap,
    RoadmapLevel,
    Summary,
    VideoInfo,
)

_CACHED = (get_settings, get_memory_store, base.get_llm)  # originals, before any monkeypatching


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("YOUTUBE_API_KEY", "test-youtube-key")
    monkeypatch.setenv("MEMORY_PATH", str(tmp_path / "memory.json"))
    monkeypatch.setenv("LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("RETRY_BACKOFF_SECONDS", "0")
    monkeypatch.setenv("LLM_MAX_RETRIES", "2")
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    monkeypatch.setenv("LANGSMITH_API_KEY", "")
    for cache in _CACHED:
        cache.cache_clear()
    yield
    for cache in _CACHED:
        cache.cache_clear()


def make_quiz(n: int = 10) -> QuizSet:
    return QuizSet(
        questions=[
            QuizQuestion(
                question=f"Question {i}?",
                options=["opt a", "opt b", "opt c", "opt d"],
                correct_answer="ABCD"[i % 4],
                explanation="Because.",
            )
            for i in range(n)
        ]
    )


def make_summary() -> Summary:
    return Summary(
        executive_summary="A summary.",
        key_concepts=[KeyConcept(name="Pod", explanation="Smallest deployable unit.")],
        practical_applications=["Run microservices"],
        interview_questions=[InterviewQA(question="What is a pod?", answer="Grouped containers.")],
    )


def make_roadmap() -> Roadmap:
    return Roadmap(
        levels=[
            RoadmapLevel(
                level=name,
                concepts=["c1"],
                learning_goals=["g1"],
                recommended_sequence=["s1"],
            )
            for name in ["Beginner", "Intermediate", "Advanced", "Expert"]
        ]
    )


class FakeLLM:
    """Stands in for ChatGoogleGenerativeAI; records which schemas were requested."""

    def __init__(self, include_quiz=True, fail_on=(), quiz_size=10):
        self.include_quiz = include_quiz
        self.fail_on = set(fail_on)
        self.quiz_size = quiz_size
        self.calls: list[str] = []

    def with_structured_output(self, schema):
        return _Structured(self, schema)

    def invoke(self, messages):
        self.calls.append("study_guide")
        if "study_guide" in self.fail_on:
            raise RuntimeError("boom")
        return AIMessage(content="# Guide\n\n## Overview\nText")


class _Structured:
    def __init__(self, llm, schema):
        self.llm, self.schema = llm, schema

    def invoke(self, messages):
        name = self.schema.__name__
        self.llm.calls.append(name)
        if name in self.llm.fail_on:
            raise RuntimeError("boom")
        builders = {
            "Plan": lambda: Plan(
                search_query="kubernetes tutorial",
                learning_objectives=["Learn pods"],
                focus_areas=["pods"],
                include_quiz=self.llm.include_quiz,
                steps=["search"],
            ),
            "Summary": make_summary,
            "Roadmap": make_roadmap,
            "QuizSet": lambda: make_quiz(self.llm.quiz_size),
        }
        return builders[name]()


@pytest.fixture
def fake_llm(monkeypatch):
    llm = FakeLLM()
    monkeypatch.setattr(base, "get_llm", lambda: llm)
    return llm


@pytest.fixture
def sample_videos():
    return [
        VideoInfo(
            video_id=f"vid{i}",
            title=f"Video {i}",
            channel="Chan",
            url=f"https://www.youtube.com/watch?v=vid{i}",
            views=1000 * i,
            description=f"Description {i}",
            duration="10:00",
        )
        for i in range(1, 4)
    ]
