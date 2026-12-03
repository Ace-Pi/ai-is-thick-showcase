from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class VisualSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    background: str
    primary_text: str
    accent: str
    robot_light: str
    robot: str
    annotations: str


class BrandSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    series_name: str = Field(min_length=1, max_length=240)
    thesis: str = Field(min_length=1)
    tone: list[str]
    avoid: list[str]
    must: list[str]
    visual: VisualSettings
    poster_sizes: list[str]
    human_approval_required: Literal[True] = True
    automatic_publishing: Literal[False] = False


class StorageSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data_path: str = Field(min_length=1)
    export_path: str = Field(min_length=1)


class SettingsResponse(BaseModel):
    brand: BrandSettings | None
    storage: StorageSettings
