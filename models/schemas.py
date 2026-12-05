"""Domain models shared by tools, agents, the graph and the UI."""

from pydantic import BaseModel, Field, field_validator

LEVEL_ORDER = ["Beginner", "Intermediate", "Advanced", "Expert"]


class VideoInfo(BaseModel):
    video_id: str
    title: str
    channel: str
    url: str
    views: int | None = None
    description: str = ""
    duration: str = ""
    published_at: str = ""

    @property
    def thumbnail_url(self) -> str:
        return f"https://i.ytimg.com/vi/{self.video_id}/hqdefault.jpg"


class Plan(BaseModel):
    """Execution plan produced by the planner agent."""

    search_query: str
    learning_objectives: list[str] = Field(default_factory=list)
    focus_areas: list[str] = Field(default_factory=list)
    include_quiz: bool = True
    steps: list[str] = Field(default_factory=list)


class KeyConcept(BaseModel):
    name: str
    explanation: str


class InterviewQA(BaseModel):
    question: str
    answer: str


class Summary(BaseModel):
    executive_summary: str
    key_concepts: list[KeyConcept]
    practical_applications: list[str]
    interview_questions: list[InterviewQA]


class RoadmapLevel(BaseModel):
    level: str
    concepts: list[str]
    learning_goals: list[str]
    recommended_sequence: list[str]


class Roadmap(BaseModel):
    levels: list[RoadmapLevel]

    @field_validator("levels")
    @classmethod
    def _sort_levels(cls, levels: list[RoadmapLevel]) -> list[RoadmapLevel]:
        def rank(item: RoadmapLevel) -> int:
            name = item.level.strip().title()
            return LEVEL_ORDER.index(name) if name in LEVEL_ORDER else len(LEVEL_ORDER)

        return sorted(levels, key=rank)


class QuizQuestion(BaseModel):
    question: str
    options: list[str]
    correct_answer: str
    explanation: str

    @field_validator("options")
    @classmethod
    def _four_options(cls, options: list[str]) -> list[str]:
        if len(options) != 4:
            raise ValueError("each question needs exactly 4 options")
        return options

    @field_validator("correct_answer")
    @classmethod
    def _letter(cls, value: str) -> str:
        letter = value.strip()[:1].upper()
        if letter not in {"A", "B", "C", "D"}:
            raise ValueError("correct_answer must be A, B, C or D")
        return letter

    @property
    def correct_index(self) -> int:
        return "ABCD".index(self.correct_answer)


class QuizSet(BaseModel):
    questions: list[QuizQuestion]
