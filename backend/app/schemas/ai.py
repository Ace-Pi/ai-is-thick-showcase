from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


TaskType = Literal[
    "lesson_extractor",
    "content_strategist",
    "writer",
    "visual_director",
    "creative_motif_director",
    "creative_motif_developer",
    "creative_motif_reviewer",
    "experience_writer",
    "experience_carousel_planner",
]
ProviderName = Literal["ollama", "openai", "anthropic"]


class AIProfileFields(BaseModel):
    provider: ProviderName
    model: str = Field(min_length=1, max_length=240)
    temperature: float = Field(ge=0, le=2)
    token_limit: int = Field(ge=128, le=100_000)
    timeout_seconds: float = Field(ge=1, le=600)
    max_retries: int = Field(ge=0, le=5)


class AIProfileSeed(AIProfileFields):
    model_config = ConfigDict(extra="forbid")

    task_type: TaskType


class AIProfileUpdate(AIProfileFields):
    model_config = ConfigDict(extra="forbid")


class AIProfileRead(AIProfileSeed):
    model_config = ConfigDict(from_attributes=True)

    updated_at: datetime


class ProviderStatus(BaseModel):
    name: ProviderName
    configured: bool
    healthy: bool
    detail: str
    models: list[str] = Field(default_factory=list)


class AICallLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_type: str
    provider: str
    model: str
    started_at: datetime
    duration_ms: int
    input_tokens: int | None
    output_tokens: int | None
    success: bool
    retry_count: int
    error: str | None


class LessonExtractionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rough_text: str = Field(min_length=1)
    source_id: int | None = None


class LessonExtractionSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=240)
    summary: str = Field(min_length=1)
    category: str = Field(min_length=1, max_length=120)
    project: str | None = Field(default=None, max_length=240)
    content_potential: Literal["low", "medium", "high"] = "medium"
    trying_to_do: str | None = None
    what_went_wrong: str | None = None
    what_tried: str | None = None
    what_fixed_it: str | None = None
    why_fix_worked: str | None = None
    what_learned: str | None = None
    where_used: str | None = None
    tags: list[str] = Field(default_factory=list)
    evidence_strength: Literal["low", "medium", "high"] | None = None


class AngleSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hook: str = Field(min_length=1, max_length=500)
    angle: str = Field(min_length=1, max_length=1000)
    core_message: str = Field(min_length=1, max_length=1000)
    story_angle: str = Field(min_length=1, max_length=1000)
    takeaway: str = Field(min_length=1, max_length=1000)


class AngleSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    angles: list[AngleSuggestion] = Field(min_length=3, max_length=3)


class ContentBriefSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hook: str = Field(min_length=1, max_length=500)
    problem: str = Field(min_length=1, max_length=2000)
    discovery: str = Field(min_length=1, max_length=2000)
    fix: str = Field(min_length=1, max_length=2000)
    rule: str = Field(min_length=1, max_length=1000)
    takeaway: str = Field(min_length=1, max_length=1000)


class PlatformDraftSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platform: Literal["linkedin", "x"]
    title: str | None = None
    body: str = Field(min_length=1, max_length=20_000)


class VisualConceptSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metaphor: str
    desired_pose_tags: list[str]
    template_suggestion: str
    headline: str
    subheadline: str | None = None
    annotation: str | None = None


class VisualCopyOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=40)
    annotations: list[str] = Field(min_length=2, max_length=2)
    footer: str = Field(min_length=1, max_length=180)


class VisualCopyOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    options: list[VisualCopyOption] = Field(min_length=3, max_length=3)
