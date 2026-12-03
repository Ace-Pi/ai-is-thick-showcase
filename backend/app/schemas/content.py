from datetime import datetime
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, model_validator

from app.schemas.ai import (
    AngleSuggestion,
    ContentBriefSuggestion,
    PlatformDraftSuggestion,
)
from app.schemas.knowledge import LessonRead
from app.schemas.visual import PosterExportRead, VisualConceptRead


PlatformName = Literal["linkedin", "x"]
ContentVersionStatus = Literal["draft", "approved"]
PackageStatus = Literal["drafting", "approved", "ready", "published"]


class ContentPackageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    series_item_id: int = Field(gt=0)


class ContentSeriesItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    position: int
    working_title: str
    status: str
    series_id: int
    series_name: str
    season: int


class AngleSetRead(BaseModel):
    id: int
    version: int
    angles: list[AngleSuggestion] = Field(min_length=3, max_length=3)
    selected_index: int | None
    selected_angle: AngleSuggestion | None
    status: ContentVersionStatus
    generated_at: datetime
    approved_at: datetime | None


class ContentBriefVersionRead(BaseModel):
    id: int
    version: int
    angle_set_id: int
    content: ContentBriefSuggestion
    status: ContentVersionStatus
    created_at: datetime
    approved_at: datetime | None


class PlatformDraftVersionRead(BaseModel):
    id: int
    platform: PlatformName
    version: int
    content: PlatformDraftSuggestion
    status: ContentVersionStatus
    created_at: datetime
    approved_at: datetime | None


class ContentPackageSummary(BaseModel):
    id: int
    status: PackageStatus
    selected_visual_concept_id: int | None
    lesson: LessonRead
    series_item: ContentSeriesItemRead | None
    updated_at: datetime
    approved_at: datetime | None
    published_at: datetime | None
    publication_platforms: list[PlatformName] = Field(default_factory=list)


class PublicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platform: PlatformName
    url: AnyHttpUrl


class VisualSelectionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    visual_concept_id: int = Field(gt=0)


class PublicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    platform: PlatformName
    url: str
    published_at: datetime


class ContentPackageRead(ContentPackageSummary):
    angle_sets: list[AngleSetRead]
    brief_versions: list[ContentBriefVersionRead]
    draft_versions: list[PlatformDraftVersionRead]
    visual_concepts: list[VisualConceptRead] = Field(default_factory=list)
    poster_exports: list[PosterExportRead] = Field(default_factory=list)
    publications: list[PublicationRead] = Field(default_factory=list)


class AngleSelectionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selected_index: int = Field(ge=0, le=2)
    edited_angle: AngleSuggestion | None = None


class ContentBriefUpdate(ContentBriefSuggestion):
    model_config = ConfigDict(extra="forbid")


class PlatformDraftUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=240)
    body: str = Field(min_length=1)


class DraftGenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platforms: list[PlatformName] = Field(
        default_factory=lambda: ["linkedin", "x"], min_length=1, max_length=2
    )

    @model_validator(mode="after")
    def require_unique_platforms(self) -> "DraftGenerationRequest":
        if len(self.platforms) != len(set(self.platforms)):
            raise ValueError("Each platform may only be generated once per request")
        return self
