"""Roadmap agent: Beginner -> Expert learning path."""

from agents.base import run_structured
from models.schemas import Roadmap
from models.state import WorkflowState
from utils.observability import instrumented

SYSTEM = (
    "You are a curriculum designer. Build a learning roadmap with exactly four levels, in "
    "this order: Beginner, Intermediate, Advanced, Expert. For every level give: concepts "
    "to learn, concrete learning goals, and a recommended sequence (ordered steps, "
    "including hands-on practice). Ground the roadmap in the supplied summary."
)
HUMAN = "Topic: {topic}\nFocus areas: {focus}\n\nSummary (JSON):\n{summary}"


@instrumented("roadmap_agent")
def roadmap_node(state: WorkflowState) -> dict:
    roadmap = run_structured(
        Roadmap,
        SYSTEM,
        HUMAN,
        topic=state.topic,
        focus=", ".join(state.plan.focus_areas) if state.plan else state.topic,
        summary=state.summary.model_dump_json() if state.summary else "{}",
    )
    return {"roadmap": roadmap}
