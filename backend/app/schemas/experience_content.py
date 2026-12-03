from datetime import datetime
from typing import Any, Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, model_validator
from app.schemas.visual import VisualConceptUpdate
from app.schemas.carousel import CarouselRead
from app.schemas.experience import ExperienceRead

StoryField = Literal["what_i_was_trying_to_do", "what_went_wrong", "what_i_tried", "what_fixed_it", "why_fix_worked", "what_i_learned", "where_used"]
ClaimType = Literal["documented_fact", "user_recollection", "inference", "unverified_outcome"]

class ReviewQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: StoryField
    question: str = Field(min_length=1, max_length=500)
    claim_type: ClaimType

class StoryReviewSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    questions: list[ReviewQuestion] = Field(max_length=8)

class QuestionRead(ReviewQuestion):
    status: Literal["pending", "answered", "skipped", "later"] = "pending"
    answer: str | None = None

class StoryReviewRead(BaseModel):
    id: int
    questions: list[QuestionRead]

class QuestionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["answered", "skipped", "later"]
    answer: str | None = Field(default=None, max_length=8000)
    claim_type: ClaimType = "user_recollection"

    @model_validator(mode="after")
    def require_answer(self):
        if self.status == "answered" and (not self.answer or not self.answer.strip()):
            raise ValueError("Enter an answer before accepting it")
        return self

class PackageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: Literal["poster", "carousel"]

class OutlineUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outline: str = Field(max_length=8000)

class OutlineSuggestion(OutlineUpdate):
    outline: str = Field(min_length=1, max_length=8000)

class CaptionContent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    hook: str = Field(min_length=1, max_length=500)
    personal_context: str = Field(max_length=4000)
    what_happened: str = Field(max_length=4000)
    what_changed: str = Field(max_length=4000)
    takeaway: str = Field(max_length=1000)
    body: str = Field(min_length=1, max_length=3000)

class CaptionRead(BaseModel):
    id: int
    version: int
    platform: Literal["linkedin"]
    status: Literal["draft", "approved"]
    content: CaptionContent
    created_at: datetime
    approved_at: datetime | None
    source_snapshot: dict[str, Any]

class PosterRead(BaseModel):
    id: int
    version: int
    status: Literal["draft", "approved"]
    content: VisualConceptUpdate
    export_url: str | None
    created_at: datetime
    approved_at: datetime | None


class ExperiencePublicationRead(BaseModel):
    id: int
    platform: Literal["linkedin"]
    url: str
    published_at: datetime


class ExperiencePackageRead(BaseModel):
    id: int
    experience_id: int
    format: Literal["poster", "carousel"]
    status: Literal["drafting", "approved", "ready", "published"]
    outline: str | None
    current_caption_version_id: int | None
    current_visual_version_id: int | None
    approved_at: datetime | None
    published_at: datetime | None = None
    captions: list[CaptionRead]
    posters: list[PosterRead]
    carousels: list[CarouselRead] = Field(default_factory=list)
    publications: list["ExperiencePublicationRead"] = Field(default_factory=list)


class ExperiencePublicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    platform: Literal["linkedin"] = "linkedin"
    url: AnyHttpUrl


class ExperiencePackageSummary(BaseModel):
    id: int
    format: Literal["poster", "carousel"]
    status: Literal["drafting", "approved", "ready", "published"]
    approved_at: datetime | None
    published_at: datetime | None
    publications: list[ExperiencePublicationRead] = Field(default_factory=list)


class ExperienceLibraryItem(ExperienceRead):
    packages: list[ExperiencePackageSummary] = Field(default_factory=list)
