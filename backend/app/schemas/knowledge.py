from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


LessonStatus = Literal["unused", "used", "archived"]
EvidenceType = Literal[
    "github_commit",
    "conversation",
    "document",
    "screenshot",
    "measurement",
    "manual_note",
]
CandidateStatus = Literal["pending", "accepted", "dismissed"]


class LessonFields(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    summary: str = Field(min_length=1)
    category: str = Field(min_length=1, max_length=120)
    project: str | None = Field(default=None, max_length=240)
    status: LessonStatus = "unused"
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


class LessonCreate(LessonFields):
    model_config = ConfigDict(extra="forbid")

    key: str | None = Field(default=None, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class LessonUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=240)
    summary: str | None = Field(default=None, min_length=1)
    category: str | None = Field(default=None, min_length=1, max_length=120)
    project: str | None = Field(default=None, max_length=240)
    status: LessonStatus | None = None
    content_potential: Literal["low", "medium", "high"] | None = None
    trying_to_do: str | None = None
    what_went_wrong: str | None = None
    what_tried: str | None = None
    what_fixed_it: str | None = None
    why_fix_worked: str | None = None
    what_learned: str | None = None
    where_used: str | None = None
    tags: list[str] | None = None
    evidence_strength: Literal["low", "medium", "high"] | None = None

    @model_validator(mode="after")
    def protect_required_fields(self) -> "LessonUpdate":
        supplied = self.model_fields_set
        required = {"title", "summary", "category", "status", "content_potential", "tags"}
        if any(field in supplied and getattr(self, field) is None for field in required):
            raise ValueError("Required Lesson fields cannot be null")
        return self


class LessonRead(LessonFields):
    model_config = ConfigDict(from_attributes=True)

    id: int
    key: str
    used_count: int
    series_use_count: int = 0
    series_count: int = 0
    created_at: datetime
    updated_at: datetime


class LessonList(BaseModel):
    items: list[LessonRead]
    total: int


class EvidenceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: EvidenceType
    title: str = Field(min_length=1, max_length=240)
    source_id: int | None = None
    reference: str | None = Field(default=None, max_length=1000)
    description: str | None = None
    source_url: str | None = Field(default=None, max_length=2000)
    commit_sha: str | None = Field(default=None, max_length=80)
    file_path: str | None = Field(default=None, max_length=2000)


class EvidenceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: EvidenceType | None = None
    title: str | None = Field(default=None, min_length=1, max_length=240)
    source_id: int | None = None
    reference: str | None = Field(default=None, max_length=1000)
    description: str | None = None
    source_url: str | None = Field(default=None, max_length=2000)
    commit_sha: str | None = Field(default=None, max_length=80)
    file_path: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def protect_required_fields(self) -> "EvidenceUpdate":
        if "title" in self.model_fields_set and self.title is None:
            raise ValueError("Evidence title cannot be null")
        if "type" in self.model_fields_set and self.type is None:
            raise ValueError("Evidence type cannot be null")
        return self


class EvidenceRead(EvidenceCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lesson_id: int
    created_at: datetime


class LessonSeriesUse(BaseModel):
    id: int
    series_id: int
    series_name: str
    season: int
    position: int
    working_title: str
    status: str


class LessonDetail(LessonRead):
    evidence: list[EvidenceRead]
    series_uses: list[LessonSeriesUse]


class LessonStructureSuggestion(BaseModel):
    """AI-drafted narrative fields that remain subject to human review."""

    model_config = ConfigDict(extra="forbid")

    trying_to_do: str | None = None
    what_went_wrong: str | None = None
    what_tried: str | None = None
    what_fixed_it: str | None = None
    why_fix_worked: str | None = None
    what_learned: str | None = None
    where_used: str | None = None
    evidence_quotes: dict[str, list[str]] = Field(default_factory=dict)


class SourceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=240)
    external_id: str | None = Field(default=None, max_length=500)
    last_scanned_ref: str | None = Field(default=None, max_length=240)
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class SourceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str | None = Field(default=None, min_length=1, max_length=60)
    name: str | None = Field(default=None, min_length=1, max_length=240)
    external_id: str | None = Field(default=None, max_length=500)
    last_scanned_ref: str | None = Field(default=None, max_length=240)
    metadata_json: dict[str, Any] | None = None

    @model_validator(mode="after")
    def protect_required_fields(self) -> "SourceUpdate":
        if "type" in self.model_fields_set and self.type is None:
            raise ValueError("Source type cannot be null")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Source name cannot be null")
        if "metadata_json" in self.model_fields_set and self.metadata_json is None:
            raise ValueError("Source metadata cannot be null")
        return self


class SourceRead(SourceCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    last_scanned_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CandidateCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rough_text: str = Field(min_length=1)
    source_id: int | None = None
    suggested_lesson_json: dict[str, Any] | None = None


class CandidateUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rough_text: str | None = Field(default=None, min_length=1)
    source_id: int | None = None
    suggested_lesson_json: dict[str, Any] | None = None

    @model_validator(mode="after")
    def protect_rough_text(self) -> "CandidateUpdate":
        if "rough_text" in self.model_fields_set and self.rough_text is None:
            raise ValueError("Candidate rough text cannot be null")
        return self


class CandidateRead(CandidateCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: CandidateStatus
    accepted_lesson_id: int | None
    created_at: datetime
    reviewed_at: datetime | None


class CandidateAccept(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lesson: LessonCreate
