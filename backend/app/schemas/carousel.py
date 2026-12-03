from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.schemas.visual import CreativeMotif, RobotComposition, VisualMotif

CarouselType = Literal["story", "comparison", "technical_breakdown"]
SlideRole = Literal["hook", "context", "failure", "diagnosis", "fix", "result", "takeaway"]
VisualType = Literal["statement", "diagram", "comparison", "process", "evidence", "takeaway"]

class SlideCopy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    headline: str = Field(min_length=1, max_length=160)
    body: str = Field(default="", max_length=800)
    annotation: str | None = Field(default=None, max_length=100)

class SlideSuggestion(SlideCopy):
    slide_role: SlideRole
    visual_type: VisualType
    desired_pose_tags: list[str] = Field(default_factory=list, max_length=10)

class SlideAnnotationLayout(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: float = Field(default=10, ge=0, le=80)
    y: float = Field(default=30, ge=0, le=75)
    width: float = Field(default=42, ge=10, le=90)
    font_size: int = Field(default=30, ge=18, le=60)

class SlideContent(SlideSuggestion):
    robot_asset_id: int = Field(gt=0)
    secondary_robot_asset_id: int | None = Field(default=None, gt=0)
    template_id: int = Field(gt=0)
    robot_composition: RobotComposition = Field(default_factory=RobotComposition)
    secondary_robot_composition: RobotComposition | None = None
    annotation_layout: SlideAnnotationLayout | None = None
    motif_prompt: str | None = Field(default=None, max_length=2000)
    motif: VisualMotif | CreativeMotif | None = None

    @model_validator(mode="after")
    def second_robot_defaults(self):
        if self.secondary_robot_asset_id is None:
            self.secondary_robot_composition = None
        elif self.secondary_robot_composition is None:
            self.secondary_robot_composition = RobotComposition(
                mode="free", scale=0.72, position_x=61, position_y=78,
            )
        return self

class CarouselOutline(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=240)
    carousel_type: CarouselType
    slides: list[SlideSuggestion] = Field(min_length=4, max_length=8)

    @model_validator(mode="after")
    def roles(self):
        if self.slides[0].slide_role != "hook" or self.slides[-1].slide_role != "takeaway":
            raise ValueError("Begin with a hook and finish with a takeaway")
        return self

class CarouselGenerate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    carousel_type: CarouselType = "story"
    slide_count: int | None = Field(default=None, ge=4, le=8)

class SlideOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slide_ids: list[int] = Field(min_length=4, max_length=8)

class SlideRead(BaseModel):
    id: int
    position: int
    content: SlideContent
    approved_at: datetime | None

class CarouselRead(BaseModel):
    id: int
    package_id: int
    version: int
    title: str
    carousel_type: CarouselType
    status: str
    outline_approved_at: datetime | None
    approved_at: datetime | None
    slides: list[SlideRead]
    slide_count: int
    exports: dict[str, str]
