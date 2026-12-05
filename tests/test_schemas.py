import pytest
from pydantic import ValidationError

from models.schemas import QuizQuestion, Roadmap, RoadmapLevel


def _q(**overrides):
    base = {
        "question": "Q?",
        "options": ["a", "b", "c", "d"],
        "correct_answer": "b",
        "explanation": "x",
    }
    return QuizQuestion(**{**base, **overrides})


def test_correct_answer_is_normalised():
    q = _q(correct_answer=" c) third option")
    assert q.correct_answer == "C" and q.correct_index == 2


def test_requires_four_options():
    with pytest.raises(ValidationError):
        _q(options=["a", "b", "c"])


def test_rejects_invalid_letter():
    with pytest.raises(ValidationError):
        _q(correct_answer="Z")


def test_roadmap_levels_are_sorted():
    def lvl(name):
        return RoadmapLevel(level=name, concepts=[], learning_goals=[], recommended_sequence=[])

    roadmap = Roadmap(levels=[lvl("expert"), lvl("Beginner"), lvl("Advanced"), lvl("Intermediate")])
    assert [x.level for x in roadmap.levels] == ["Beginner", "Intermediate", "Advanced", "expert"]
