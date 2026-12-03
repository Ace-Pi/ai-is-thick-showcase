from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


SeriesItemStatus = Literal["planned", "drafting", "approved", "ready", "published"]


class SeriesLessonSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    key: str
    title: str
    category: str
    project: str | None


class SeriesItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    position: int
    working_title: str
    status: SeriesItemStatus
    lesson: SeriesLessonSummary


class SeriesRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    season: int
    status: str
    items: list[SeriesItemRead]


class SeriesItemMove(BaseModel):
    model_config = ConfigDict(extra="forbid")

    direction: Literal["up", "down"]


class SeriesItemUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    working_title: str | None = Field(default=None, min_length=1, max_length=240)
    status: SeriesItemStatus | None = None


class SeriesItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lesson_id: int = Field(gt=0)
    working_title: str | None = Field(default=None, min_length=1, max_length=240)


class SeriesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = None
    status: str | None = Field(default=None, min_length=1, max_length=40)

    @model_validator(mode="after")
    def protect_required_fields(self) -> "SeriesUpdate":
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Series name cannot be null")
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("Series status cannot be null")
        return self


class DashboardNextItem(BaseModel):
    series_id: int
    series_item_id: int
    position: int
    working_title: str
    lesson_id: int


class DashboardNextPost(BaseModel):
    track: Literal["general_lesson", "personal_experience"]
    package_id: int
    title: str
    format: str
    planned_date: date


class DashboardSummary(BaseModel):
    lesson_count: int
    unused_lessons: int
    drafts: int
    ready: int
    published: int
    next_planned_item: DashboardNextItem | None
    total_experiences: int
    experiences_needing_review: int
    ready_experience_posters: int
    ready_experience_carousels: int
    published_experience_packages: int
    next_planned_post: DashboardNextPost | None
