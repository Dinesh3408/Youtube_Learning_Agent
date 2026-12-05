"""Study guide agent: final markdown document."""

from agents.base import run_text
from models.state import WorkflowState
from utils.observability import instrumented

SYSTEM = (
    "You are a technical writer producing a polished markdown study guide. Use exactly these "
    "top-level sections (H2 headings), in order: Overview, Important Concepts, Definitions, "
    "Examples, Learning Path, Best Practices, Further Learning, Interview Preparation. "
    "Examples should include short code or command snippets in fenced blocks when the topic "
    "is technical. In Further Learning, link the provided videos using markdown links. "
    "Start with an H1 title. Output markdown only, with no preamble."
)
HUMAN = (
    "Topic: {topic}\n\nSummary (JSON):\n{summary}\n\nRoadmap (JSON):\n{roadmap}\n\n"
    "Recommended videos:\n{videos}"
)


def _video_lines(state: WorkflowState) -> str:
    return "\n".join(f"- [{v.title}]({v.url}) by {v.channel}" for v in state.videos) or "none"


@instrumented("study_guide_agent")
def study_guide_node(state: WorkflowState) -> dict:
    guide = run_text(
        SYSTEM,
        HUMAN,
        label="study_guide",
        topic=state.topic,
        summary=state.summary.model_dump_json() if state.summary else "{}",
        roadmap=state.roadmap.model_dump_json() if state.roadmap else "{}",
        videos=_video_lines(state),
    )
    return {"study_guide": guide}
