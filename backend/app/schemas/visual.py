from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


AssetType = Literal["robot", "background", "poster", "screenshot", "reference"]
VisualStatus = Literal["draft", "approved"]
PosterSize = Literal["1080x1350", "1080x1080"]
RobotFacing = Literal["left", "right", "front"]
RobotPreferredSide = Literal["left", "right", "center"]
RobotAnchor = Literal["feet", "center"]
RobotInteractionMode = Literal["none", "free", "anchor", "present", "react", "celebrate", "point"]
RobotInteractionTarget = str
MotifKind = Literal[
    "agent_flow",
    "context_boundary",
    "verification_loop",
    "tool_stack",
    "before_after",
]
MotifKindChoice = Literal["auto", "creative_image", "creative_svg", "agent_flow", "context_boundary", "verification_loop", "tool_stack", "before_after"]
MotifNodeRole = Literal[
    "context",
    "agent",
    "mcp",
    "tool",
    "result",
    "verify",
    "before",
    "after",
    "inside",
    "outside",
    "layer",
    "neutral",
]


class RobotAssetMetadata(BaseModel):
    """Optional composition hints kept alongside the existing asset metadata."""

    model_config = ConfigDict(extra="allow")

    pose: str | None = None
    facing: RobotFacing | None = None
    interaction_roles: list[str] | None = None
    preferred_side: RobotPreferredSide | None = None
    allow_flip: bool | None = None
    anchor: RobotAnchor | None = None


class RobotComposition(BaseModel):
    """Human-editable, bounded instructions for placing a robot on a poster."""

    model_config = ConfigDict(extra="forbid")

    mode: RobotInteractionMode = "none"
    target: RobotInteractionTarget = Field(default="none", min_length=1, max_length=80, pattern=r"^(none|headline|subheadline|annotation|footer|motif|motif-(llm|tools|result|before|after|boundary|verify|stack)|motif-node:[a-z0-9-]+)$")
    side: RobotPreferredSide = "center"
    flip: bool = False
    scale: float = Field(default=1.0, ge=0.5, le=1.5)
    rotation: float = Field(default=0.0, ge=-8.0, le=8.0)
    offset_x: int = Field(default=0, ge=-360, le=360)
    offset_y: int = Field(default=0, ge=-360, le=360)
    position_x: int = Field(default=50, ge=0, le=100)
    position_y: int = Field(default=75, ge=0, le=100)


class AssetCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str | None = Field(default=None, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=160)
    name: str = Field(min_length=1, max_length=240)
    type: AssetType
    category: str = Field(min_length=1, max_length=120)
    file_path: str | None = Field(default=None, max_length=2000)
    tags: list[str] = Field(default_factory=list)
    approved: bool = False
    metadata_json: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_robot_metadata(self) -> "AssetCreate":
        if self.type == "robot":
            RobotAssetMetadata.model_validate(self.metadata_json)
        return self


class AssetUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=240)
    category: str | None = Field(default=None, min_length=1, max_length=120)
    file_path: str | None = Field(default=None, max_length=2000)
    tags: list[str] | None = None
    approved: bool | None = None
    metadata_json: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_metadata(self) -> "AssetUpdate":
        if self.metadata_json is not None:
            RobotAssetMetadata.model_validate(self.metadata_json)
        return self


class AssetRead(AssetCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    key: str
    created_at: datetime
    updated_at: datetime


class PosterTemplateSeed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1, max_length=160)
    name: str = Field(min_length=1, max_length=240)
    layout_type: str = Field(min_length=1, max_length=80)
    template_config_json: dict[str, Any] = Field(default_factory=dict)
    active: bool = True


class PosterTemplateRead(PosterTemplateSeed):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime


class VisualMotifNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=40, pattern=r"^[a-z0-9-]+$")
    label: str = Field(min_length=1, max_length=64)
    role: MotifNodeRole = "neutral"


class VisualMotifEdge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str = Field(min_length=1, max_length=40)
    target: str = Field(min_length=1, max_length=40)
    label: str | None = Field(default=None, max_length=36)


class VisualMotif(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: MotifKind = "agent_flow"
    title: str = Field(min_length=1, max_length=80)
    caption: str | None = Field(default=None, max_length=180)
    nodes: list[VisualMotifNode] = Field(min_length=2, max_length=8)
    edges: list[VisualMotifEdge] = Field(default_factory=list, max_length=12)
    accent_node: str | None = Field(default=None, max_length=40)
    boundary_label: str | None = Field(default=None, max_length=48)
    before_label: str | None = Field(default=None, max_length=48)
    after_label: str | None = Field(default=None, max_length=48)

    @model_validator(mode="after")
    def validate_graph_references(self) -> "VisualMotif":
        node_ids = [node.id for node in self.nodes]
        known_ids = set(node_ids)
        if len(known_ids) != len(node_ids):
            raise ValueError("Motif node IDs must be unique")
        for edge in self.edges:
            if edge.source not in known_ids or edge.target not in known_ids:
                raise ValueError("Motif edges must connect named nodes")
        if self.accent_node is not None and self.accent_node not in known_ids:
            raise ValueError("The motif accent node must name a node")
        if self.kind == "before_after":
            roles = {node.role for node in self.nodes}
            if not {"before", "after"} <= roles:
                raise ValueError("A before_after motif requires before and after nodes")
        if self.kind == "context_boundary":
            roles = {node.role for node in self.nodes}
            if not ({"context", "inside"} & roles) or "outside" not in roles:
                raise ValueError("A context_boundary motif requires inside and outside nodes")
        if self.kind == "verification_loop" and not any(node.role == "verify" for node in self.nodes):
            raise ValueError("A verification_loop motif requires a verification node")
        return self


class CreativeMotif(BaseModel):
    """An archived illustration and its immutable generation identity."""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["creative_svg", "creative_image"] = "creative_svg"
    title: str = Field(min_length=1, max_length=80)
    generation_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    review_status: Literal["passed", "review_unavailable", "needs_user_review"] = "review_unavailable"
    recovery_note: str | None = Field(default=None, max_length=300)
    nodes: list[VisualMotifNode] = Field(default_factory=list, max_length=0)
    edges: list[VisualMotifEdge] = Field(default_factory=list, max_length=0)


class MotifGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operation: Literal["generate", "update_labels"] = "generate"
    prompt: str | None = Field(default=None, max_length=2000)
    kind: MotifKindChoice = "auto"
    correction: str | None = Field(default=None, max_length=1000)


class AnnotationLayout(BaseModel):
    """Manual position uses the annotation's top-left corner as poster percentages."""

    model_config = ConfigDict(extra="forbid")
    x: float = Field(default=10, ge=0, le=90)
    y: float = Field(default=60, ge=0, le=95)
    width: float = Field(default=42, ge=10, le=100)
    font_size: int = Field(default=42, ge=20, le=80)


class VisualConceptUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metaphor: str = Field(min_length=1, max_length=4000)
    motif_prompt: str | None = Field(default=None, max_length=2000)
    motif: VisualMotif | CreativeMotif | None = None
    desired_pose_tags: list[str] = Field(default_factory=list)
    robot_asset_id: int = Field(gt=0)
    template_id: int = Field(gt=0)
    headline: str = Field(min_length=1, max_length=500)
    subheadline: str | None = Field(default=None, max_length=1000)
    annotation: str | None = Field(default=None, max_length=1000)
    annotations: list[str] = Field(default_factory=list, max_length=2)
    annotation_layouts: list[AnnotationLayout | None] = Field(default_factory=list, max_length=2)
    footer: str | None = Field(default=None, max_length=500)
    robot_composition: RobotComposition | None = None
    secondary_robot_asset_id: int | None = Field(default=None, gt=0)
    secondary_robot_composition: RobotComposition | None = None


class VisualConceptRead(VisualConceptUpdate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    package_id: int
    version: int
    status: VisualStatus
    created_at: datetime
    updated_at: datetime
    approved_at: datetime | None
    robot_asset: AssetRead
    template: PosterTemplateRead
    robot_composition: RobotComposition = Field(default_factory=RobotComposition)


class PosterExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    size: PosterSize = "1080x1350"
    visual_concept_id: int | None = Field(default=None, gt=0)


class PosterExportRead(BaseModel):
    id: int
    package_id: int
    visual_concept_id: int
    size: PosterSize
    width: int
    height: int
    file_path: str
    download_url: str
    created_at: datetime


class AssetFilters(BaseModel):
    type: AssetType | None = None
    category: str | None = None
    tag: str | None = None
    approved: bool | None = None


class VisualConceptSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metaphor: str = Field(min_length=1, max_length=4000)
    motif_prompt: str | None = Field(default=None, max_length=2000)
    motif: VisualMotif | None = None
    desired_pose_tags: list[str] = Field(default_factory=list, max_length=20)
    template_suggestion: str = Field(min_length=1, max_length=240)
    headline: str = Field(min_length=1, max_length=500)
    subheadline: str | None = Field(default=None, max_length=1000)
    annotation: str | None = Field(default=None, max_length=1000)
    annotations: list[str] = Field(default_factory=list, max_length=2)
    footer: str | None = Field(default=None, max_length=500)
    robot_composition: RobotComposition = Field(default_factory=RobotComposition)


class VisualPackageRead(BaseModel):
    package_id: int
    visual_concepts: list[VisualConceptRead]
    poster_exports: list[PosterExportRead]
