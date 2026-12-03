from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, utc_now


class Asset(Base):
    """Reusable local visual asset metadata.

    The file itself is deliberately kept outside the repository. Metadata can
    be seeded before the corresponding local file is available; the poster
    renderer uses a deterministic placeholder in that case.
    """

    __tablename__ = "assets"
    __table_args__ = (UniqueConstraint("key", name="uq_asset_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(160), index=True)
    name: Mapped[str] = mapped_column(String(240))
    type: Mapped[str] = mapped_column(String(40), index=True)
    category: Mapped[str] = mapped_column(String(120), index=True)
    file_path: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    approved: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    visual_concepts: Mapped[list["VisualConcept"]] = relationship(
        back_populates="robot_asset", foreign_keys="VisualConcept.robot_asset_id"
    )


class PosterTemplate(Base):
    __tablename__ = "poster_templates"
    __table_args__ = (UniqueConstraint("key", name="uq_poster_template_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(160), index=True)
    name: Mapped[str] = mapped_column(String(240))
    layout_type: Mapped[str] = mapped_column(String(80), index=True)
    template_config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    visual_concepts: Mapped[list["VisualConcept"]] = relationship(
        back_populates="template"
    )


class VisualConcept(Base):
    __tablename__ = "visual_concepts"
    __table_args__ = (
        UniqueConstraint("package_id", "version", name="uq_visual_concept_version"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(
        ForeignKey("content_packages.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int] = mapped_column(Integer)
    metaphor: Mapped[str] = mapped_column(Text)
    motif_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    motif_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    robot_composition_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    secondary_robot_composition_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    desired_pose_tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    robot_asset_id: Mapped[int] = mapped_column(
        ForeignKey("assets.id", ondelete="RESTRICT"), index=True
    )
    secondary_robot_asset_id: Mapped[int | None] = mapped_column(
        ForeignKey("assets.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    template_id: Mapped[int] = mapped_column(
        ForeignKey("poster_templates.id", ondelete="RESTRICT"), index=True
    )
    headline: Mapped[str] = mapped_column(String(500))
    subheadline: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    annotation: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    annotations_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    annotation_layouts_json: Mapped[list[dict[str, Any] | None] | None] = mapped_column(JSON, nullable=True)
    footer: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    package: Mapped["ContentPackage"] = relationship(back_populates="visual_concepts")
    robot_asset: Mapped[Asset] = relationship(back_populates="visual_concepts", foreign_keys=[robot_asset_id])
    secondary_robot_asset: Mapped[Asset | None] = relationship(foreign_keys=[secondary_robot_asset_id])
    template: Mapped[PosterTemplate] = relationship(back_populates="visual_concepts")
    poster_exports: Mapped[list["PosterExport"]] = relationship(
        back_populates="visual_concept", cascade="all, delete-orphan"
    )

    @property
    def motif(self) -> dict[str, Any] | None:
        return self.motif_json

    @property
    def robot_composition(self) -> dict[str, Any]:
        """Expose the JSON under the API's human-facing field name."""
        return self.robot_composition_json or {}

    @property
    def secondary_robot_composition(self) -> dict[str, Any] | None:
        return self.secondary_robot_composition_json

    @property
    def annotations(self) -> list[str]:
        """Return new annotation slots, falling back to the legacy single note."""
        if self.annotations_json is not None:
            values = [str(value).strip() for value in self.annotations_json]
            return values[:2]
        return [self.annotation.strip()] if self.annotation and self.annotation.strip() else []

    @property
    def annotation_layouts(self) -> list[dict[str, Any] | None]:
        return self.annotation_layouts_json or []


class PosterExport(Base):
    __tablename__ = "poster_exports"
    __table_args__ = (
        UniqueConstraint(
            "visual_concept_id", "size", name="uq_poster_export_concept_size"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(
        ForeignKey("content_packages.id", ondelete="CASCADE"), index=True
    )
    visual_concept_id: Mapped[int] = mapped_column(
        ForeignKey("visual_concepts.id", ondelete="CASCADE"), index=True
    )
    size: Mapped[str] = mapped_column(String(40), index=True)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    file_path: Mapped[str] = mapped_column(String(2000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    package: Mapped["ContentPackage"] = relationship(back_populates="poster_exports")
    visual_concept: Mapped[VisualConcept] = relationship(back_populates="poster_exports")


if TYPE_CHECKING:
    from app.models.content import ContentPackage
