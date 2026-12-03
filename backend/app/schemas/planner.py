from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


ContentTrack = Literal["general_lesson", "personal_experience"]
PlannerEntryStatus = Literal["planned", "published"]


class ContentScheduleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    track: ContentTrack
    package_id: int = Field(gt=0)
    planned_date: date
    notes: str | None = Field(default=None, max_length=2000)


class ContentScheduleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    planned_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def require_change(self):
        if not self.model_fields_set:
            raise ValueError("Provide a planned date or notes update")
        if "planned_date" in self.model_fields_set and self.planned_date is None:
            raise ValueError("Planned date cannot be null")
        return self


class SchedulePackageOption(BaseModel):
    track: ContentTrack
    package_id: int
    experience_id: int | None = None
    title: str
    format: str
    status: Literal["ready"] = "ready"


class ContentScheduleEntryRead(BaseModel):
    id: int
    track: ContentTrack
    package_id: int
    experience_id: int | None = None
    title: str
    format: str
    package_status: str
    planned_date: date
    status: PlannerEntryStatus
    notes: str | None
    created_at: datetime
    updated_at: datetime


class ContentPublicationHistoryRead(BaseModel):
    track: ContentTrack
    package_id: int
    experience_id: int | None = None
    title: str
    format: str
    platform: Literal["linkedin", "x"]
    url: str
    published_at: datetime


class ContentPlannerRead(BaseModel):
    available_packages: list[SchedulePackageOption]
    entries: list[ContentScheduleEntryRead]
    publications: list[ContentPublicationHistoryRead]
