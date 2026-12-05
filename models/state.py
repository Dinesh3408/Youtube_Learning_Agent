"""Typed LangGraph workflow state."""

from pydantic import BaseModel, Field

from models.schemas import Plan, QuizSet, Roadmap, Summary, VideoInfo


class TraceEntry(BaseModel):
    """One executed node, recorded for the UI and for debugging."""

    node: str
    status: str = "ok"
    duration_ms: int = 0
    detail: str = ""


class WorkflowState(BaseModel):
    # Input
    topic: str
    force_refresh: bool = False

    # Memory
    cache_hit: bool = False
    past_topics: list[str] = Field(default_factory=list)

    # Pipeline data
    plan: Plan | None = None
    videos: list[VideoInfo] = Field(default_factory=list)
    transcripts: dict[str, str] = Field(default_factory=dict)
    transcript_source: str = ""
    summary: Summary | None = None
    roadmap: Roadmap | None = None
    quiz: QuizSet | None = None
    study_guide: str = ""

    # Transcript retry bookkeeping
    unavailable_ids: list[str] = Field(default_factory=list)
    retryable_ids: list[str] = Field(default_factory=list)
    retry_count: int = 0

    # Diagnostics
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    fatal_error: str | None = None
    completed: bool = False
    execution_trace: list[TraceEntry] = Field(default_factory=list)
