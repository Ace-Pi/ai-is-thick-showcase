from datetime import datetime
from typing import Any
from sqlalchemy import JSON, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, utc_now

class ExperienceCarousel(Base):
    __tablename__ = "experience_carousels"
    __table_args__ = (UniqueConstraint("package_id", "version", name="uq_experience_carousel_version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("experience_packages.id", ondelete="CASCADE"), index=True)
    version: Mapped[int]
    carousel_type: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(240))
    status: Mapped[str] = mapped_column(String(40), default="draft")
    source_snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    outline_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    export_dir: Mapped[str | None] = mapped_column(nullable=True)
    export_caption_id: Mapped[int | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

class ExperienceCarouselSlide(Base):
    __tablename__ = "experience_carousel_slides"
    __table_args__ = (UniqueConstraint("carousel_id", "position", name="uq_experience_carousel_slide_position"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    carousel_id: Mapped[int] = mapped_column(ForeignKey("experience_carousels.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    content_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
