from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, utc_now


class ContentPackage(Base):
    __tablename__ = "content_packages"
    __table_args__ = (
        UniqueConstraint("series_item_id", name="uq_content_package_series_item"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    lesson_id: Mapped[int] = mapped_column(
        ForeignKey("lessons.id", ondelete="RESTRICT"), index=True
    )
    series_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("series_items.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(40), default="drafting", index=True)
    selected_visual_concept_id: Mapped[int | None] = mapped_column(
        Integer, nullable=True, index=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    lesson: Mapped["Lesson"] = relationship()
    series_item: Mapped["SeriesItem | None"] = relationship()
    angle_sets: Mapped[list["ContentAngleSet"]] = relationship(
        back_populates="package", cascade="all, delete-orphan"
    )
    brief_versions: Mapped[list["ContentBriefVersion"]] = relationship(
        back_populates="package", cascade="all, delete-orphan"
    )
    draft_versions: Mapped[list["PlatformDraftVersion"]] = relationship(
        back_populates="package", cascade="all, delete-orphan"
    )
    visual_concepts: Mapped[list["VisualConcept"]] = relationship(
        back_populates="package", cascade="all, delete-orphan"
    )
    poster_exports: Mapped[list["PosterExport"]] = relationship(
        back_populates="package", cascade="all, delete-orphan"
    )
    publications: Mapped[list["Publication"]] = relationship(
        back_populates="package", cascade="all, delete-orphan"
    )


class Publication(Base):
    __tablename__ = "publications"
    __table_args__ = (
        UniqueConstraint("package_id", "platform", name="uq_publication_package_platform"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(
        ForeignKey("content_packages.id", ondelete="CASCADE"), index=True
    )
    platform: Mapped[str] = mapped_column(String(40), index=True)
    url: Mapped[str] = mapped_column(String(2000))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    package: Mapped[ContentPackage] = relationship(back_populates="publications")


class ContentAngleSet(Base):
    __tablename__ = "content_angle_sets"
    __table_args__ = (
        UniqueConstraint("package_id", "version", name="uq_content_angle_set_version"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(
        ForeignKey("content_packages.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int] = mapped_column(Integer)
    angles: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    selected_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    selected_angle: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True
    )
    status: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    package: Mapped[ContentPackage] = relationship(back_populates="angle_sets")


class ContentBriefVersion(Base):
    __tablename__ = "content_brief_versions"
    __table_args__ = (
        UniqueConstraint("package_id", "version", name="uq_content_brief_version"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(
        ForeignKey("content_packages.id", ondelete="CASCADE"), index=True
    )
    angle_set_id: Mapped[int] = mapped_column(
        ForeignKey("content_angle_sets.id", ondelete="RESTRICT"), index=True
    )
    version: Mapped[int] = mapped_column(Integer)
    content_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    package: Mapped[ContentPackage] = relationship(back_populates="brief_versions")
    angle_set: Mapped[ContentAngleSet] = relationship()


class PlatformDraftVersion(Base):
    __tablename__ = "content_draft_versions"
    __table_args__ = (
        UniqueConstraint(
            "package_id",
            "platform",
            "version",
            name="uq_content_draft_platform_version",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(
        ForeignKey("content_packages.id", ondelete="CASCADE"), index=True
    )
    platform: Mapped[str] = mapped_column(String(40), index=True)
    version: Mapped[int] = mapped_column(Integer)
    content_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    package: Mapped[ContentPackage] = relationship(back_populates="draft_versions")


if TYPE_CHECKING:
    from app.models.lesson import Lesson
    from app.models.series import SeriesItem
    from app.models.visual import PosterExport, VisualConcept
