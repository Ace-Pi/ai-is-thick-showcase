from pydantic import BaseModel, ConfigDict, Field

from app.schemas.settings import BrandSettings
from app.schemas.visual import AssetCreate, PosterTemplateSeed


class LessonSeed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1, max_length=160)
    title: str = Field(min_length=1, max_length=240)
    category: str = Field(min_length=1, max_length=120)
    project: str | None = None
    summary: str = Field(min_length=1)
    what_learned: str | None = None
    content_potential: str = "medium"
    status: str = "unused"
    trying_to_do: str | None = None
    what_went_wrong: str | None = None
    what_tried: str | None = None
    what_fixed_it: str | None = None
    why_fix_worked: str | None = None
    where_used: str | None = None
    tags: list[str] = Field(default_factory=list)
    evidence_strength: str | None = None
    used_count: int = Field(default=0, ge=0)


class SeriesItemSeed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    position: int = Field(ge=1)
    lesson_key: str = Field(min_length=1)
    working_title: str = Field(min_length=1, max_length=240)
    status: str = "planned"


class SeriesSeed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=240)
    season: int = Field(ge=1)
    status: str = "planned"
    description: str | None = None
    items: list[SeriesItemSeed]


__all__ = ["AssetCreate", "BrandSettings", "LessonSeed", "PosterTemplateSeed", "SeriesSeed"]
