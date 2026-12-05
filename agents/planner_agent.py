"""Planner agent: turns a raw topic into a structured execution plan."""

from agents.base import LLMError, run_structured
from models.schemas import Plan
from models.state import WorkflowState
from utils.logger import get_logger
from utils.observability import instrumented

logger = get_logger("planner")

SYSTEM = (
    "You are the planner of an agentic learning system. Given a topic the user wants to "
    "learn, produce a concise execution plan. The search_query must be tuned to find "
    "high-quality educational YouTube videos (tutorials, courses, explainers). List 3-5 "
    "learning objectives and 3-6 focus areas. Set include_quiz to false only if the user "
    "explicitly asks to skip the quiz. The steps list describes the workflow in order. "
    "Return only the structured plan."
)
HUMAN = "Topic: {topic}\nTopics the learner studied before (for context only): {past}"


def default_plan(topic: str) -> Plan:
    """Deterministic fallback so a planner hiccup never blocks the pipeline."""
    return Plan(
        search_query=f"{topic} tutorial for beginners full course",
        learning_objectives=[f"Understand the fundamentals of {topic}"],
        focus_areas=[topic],
        include_quiz=True,
        steps=[
            "Search YouTube",
            "Fetch transcripts",
            "Summarize",
            "Build roadmap",
            "Generate quiz",
            "Write study guide",
        ],
    )


def create_plan(topic: str, past_topics: list[str] | None = None) -> Plan:
    try:
        plan = run_structured(
            Plan, SYSTEM, HUMAN, topic=topic, past=", ".join(past_topics or []) or "none"
        )
    except LLMError as exc:
        logger.warning("Planner fell back to the default plan: %s", exc)
        return default_plan(topic)
    if not plan.search_query.strip():
        plan.search_query = default_plan(topic).search_query
    return plan


@instrumented("planner_agent")
def planner_node(state: WorkflowState) -> dict:
    plan = create_plan(state.topic, state.past_topics)
    logger.info("Plan: query='%s' include_quiz=%s", plan.search_query, plan.include_quiz)
    return {"plan": plan}
