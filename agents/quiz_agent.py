"""Quiz agent: multiple-choice questions with explanations."""

from agents.base import run_structured
from config.settings import get_settings
from models.schemas import QuizSet
from models.state import WorkflowState
from utils.observability import instrumented

SYSTEM = (
    "You are an assessment designer. Write exactly {count} multiple-choice questions that "
    "test understanding (not trivia) of the topic, mixing difficulty levels. Every question "
    "has exactly 4 options, a correct_answer that is a single letter A, B, C or D, and a "
    "short explanation of why it is correct. Spread the correct letters across A-D."
)
HUMAN = "Topic: {topic}\n\nSummary (JSON):\n{summary}\n\nRoadmap (JSON):\n{roadmap}"


@instrumented("quiz_agent")
def quiz_node(state: WorkflowState) -> dict:
    count = get_settings().quiz_question_count
    quiz = run_structured(
        QuizSet,
        SYSTEM,
        HUMAN,
        count=count,
        topic=state.topic,
        summary=state.summary.model_dump_json() if state.summary else "{}",
        roadmap=state.roadmap.model_dump_json() if state.roadmap else "{}",
    )
    update: dict = {"quiz": QuizSet(questions=quiz.questions[:count])}
    if len(quiz.questions) < count:
        update["warnings"] = [
            *state.warnings,
            f"The model returned {len(quiz.questions)} of {count} requested quiz questions.",
        ]
    return update
