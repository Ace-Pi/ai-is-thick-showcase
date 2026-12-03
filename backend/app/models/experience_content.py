from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, utc_now


class ExperienceStoryReview(Base):
    __tablename__ = "experience_story_reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    experience_id: Mapped[int] = mapped_column(ForeignKey("experiences.id", ondelete="CASCADE"), index=True)
    questions_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ExperiencePackage(Base):
    __tablename__ = "experience_packages"
    id: Mapped[int] = mapped_column(primary_key=True)
    experience_id: Mapped[int] = mapped_column(ForeignKey("experiences.id", ondelete="RESTRICT"), index=True)
    format: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(40), default="drafting")
    outline: Mapped[str | None] = mapped_column(nullable=True)
    current_caption_version_id: Mapped[int | None] = mapped_column(nullable=True)
    current_visual_version_id: Mapped[int | None] = mapped_column(nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
    experience: Mapped["Experience"] = relationship()
    publications: Mapped[list["ExperiencePublication"]] = relationship(back_populates="package", cascade="all, delete-orphan")


class ExperiencePublication(Base):
    __tablename__ = "experience_publications"
    __table_args__ = (UniqueConstraint("package_id", "platform", name="uq_experience_publication_package_platform"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("experience_packages.id", ondelete="CASCADE"), index=True)
    platform: Mapped[str] = mapped_column(String(40), default="linkedin")
    url: Mapped[str] = mapped_column(String(2000))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    package: Mapped[ExperiencePackage] = relationship(back_populates="publications")


class ExperienceCaptionVersion(Base):
    __tablename__ = "experience_caption_versions"
    __table_args__ = (UniqueConstraint("package_id", "version", name="uq_experience_caption_version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("experience_packages.id", ondelete="CASCADE"), index=True)
    platform: Mapped[str] = mapped_column(String(40), default="linkedin")
    version: Mapped[int]
    content_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    source_snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(40), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ExperiencePosterVersion(Base):
    __tablename__ = "experience_poster_versions"
    __table_args__ = (UniqueConstraint("package_id", "version", name="uq_experience_poster_version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("experience_packages.id", ondelete="CASCADE"), index=True)
    version: Mapped[int]
    content_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    source_snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    export_path: Mapped[str | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
