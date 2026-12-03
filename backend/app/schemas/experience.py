from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

ExperienceStatus = Literal["draft", "active", "archived"]
ExperienceEvidenceType = Literal["github_commit", "screenshot", "image", "video", "log", "document", "conversation", "manual_note"]
RelationshipType = Literal["demonstrates", "supports", "expands"]

class ExperienceFields(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    project: str | None = Field(default=None, max_length=240)
    category: str | None = Field(default=None, max_length=120)
    summary: str | None = None
    what_i_was_trying_to_do: str | None = None
    what_went_wrong: str | None = None
    what_i_tried: str | None = None
    what_fixed_it: str | None = None
    why_fix_worked: str | None = None
    what_i_learned: str | None = None
    where_used: str | None = None
    status: ExperienceStatus = "draft"
    evidence_strength: Literal["recorded", "needs_supporting_evidence", "needs_personal_clarification"] | None = None

class ExperienceCreate(ExperienceFields):
    model_config = ConfigDict(extra="forbid")
    key: str | None = Field(default=None, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

class ExperienceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=1, max_length=240)
    project: str | None = Field(default=None, max_length=240)
    category: str | None = Field(default=None, max_length=120)
    summary: str | None = None
    what_i_was_trying_to_do: str | None = None
    what_went_wrong: str | None = None
    what_i_tried: str | None = None
    what_fixed_it: str | None = None
    why_fix_worked: str | None = None
    what_i_learned: str | None = None
    where_used: str | None = None
    status: ExperienceStatus | None = None
    evidence_strength: Literal["recorded", "needs_supporting_evidence", "needs_personal_clarification"] | None = None

    @model_validator(mode="after")
    def protect_required(self):
        if any(name in self.model_fields_set and getattr(self, name) is None for name in ("title", "status")):
            raise ValueError("Title and status cannot be null")
        return self

class ExperienceRead(ExperienceFields):
    model_config = ConfigDict(from_attributes=True)
    id: int
    key: str
    created_at: datetime
    updated_at: datetime

class ExperienceEvidenceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: ExperienceEvidenceType
    title: str = Field(min_length=1, max_length=240)
    reference: str | None = Field(default=None, max_length=1000)
    description: str | None = None
    source_url: str | None = Field(default=None, max_length=2000)
    commit_sha: str | None = Field(default=None, max_length=80)
    file_path: str | None = Field(default=None, max_length=2000)

class ExperienceEvidenceRead(ExperienceEvidenceCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    experience_id: int
    created_at: datetime

class ExperienceLessonLinkCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lesson_id: int = Field(gt=0)
    relationship_type: RelationshipType

class ExperienceLessonLinkRead(ExperienceLessonLinkCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    experience_id: int

class ExperienceDetail(ExperienceRead):
    evidence: list[ExperienceEvidenceRead]
    lesson_links: list[ExperienceLessonLinkRead]
