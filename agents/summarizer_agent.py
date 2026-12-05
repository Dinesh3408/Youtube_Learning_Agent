"""Summarization agent: executive summary, key concepts, applications, interview questions."""

from agents.base import run_structured
from config.settings import get_settings
from models.schemas import Summary
from models.state import WorkflowState
from utils.helpers import combine_descriptions, combine_transcripts
from utils.observability import instrumented

SYSTEM = (
    "You are an expert technical educator. Using the supplied video material, write a "
    "faithful, well-organised learning summary. Produce: an executive summary (150-250 "
    "words); 8-12 key concepts, each with a clear one-to-two sentence explanation; 5-8 "
    "practical applications; and 8 common interview questions with concise model answers. "
    "Prefer the material over outside knowledge and never invent video details."
)
HUMAN = (
    "Topic: {topic}\nLearning objectives: {objectives}\nSource type: {source_type}\n\n"
    "Video material:\n{material}"
)


def summarize(state: WorkflowState, material: str, source_type: str) -> Summary:
    objectives = "; ".join(state.plan.learning_objectives) if state.plan else state.topic
    return run_structured(
        Summary,
        SYSTEM,
        HUMAN,
        topic=state.topic,
        objectives=objectives,
        source_type=source_type,
        material=material,
    )


@instrumented("summarizer_agent")
def summarizer_node(state: WorkflowState) -> dict:
    limit = get_settings().max_transcript_chars_per_video
    warnings = list(state.warnings)
    if state.transcripts:
        material = combine_transcripts(state.videos, state.transcripts, limit)
        source_type = "transcripts"
        missing = len(state.videos) - len(state.transcripts)
        if missing:
            warnings.append(
                f"Transcripts were unavailable for {missing} of {len(state.videos)} videos; "
                "the summary uses the remaining transcripts."
            )
    else:
        material = combine_descriptions(state.videos, limit)
        source_type = "descriptions"
        warnings.append(
            "No transcripts could be retrieved; the summary is based on video titles and "
            "descriptions only and may be less detailed."
        )
    summary = summarize(state, material, source_type)
    return {"summary": summary, "transcript_source": source_type, "warnings": warnings}
