from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, utc_now


class ContentScheduleEntry(Base):
    __tablename__ = "content_schedule_entries"
    __table_args__ = (
        CheckConstraint(
            "(track = 'general_lesson' AND content_package_id IS NOT NULL AND experience_package_id IS NULL) "
            "OR (track = 'personal_experience' AND experience_package_id IS NOT NULL AND content_package_id IS NULL)",
            name="ck_schedule_track_package",
        ),
        CheckConstraint("status IN ('planned', 'published')", name="ck_schedule_status"),
        UniqueConstraint("content_package_id", name="uq_schedule_content_package"),
        UniqueConstraint("experience_package_id", name="uq_schedule_experience_package"),
        Index("ix_schedule_status_date", "status", "planned_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    track: Mapped[str] = mapped_column(String(40), nullable=False)
    content_package_id: Mapped[int | None] = mapped_column(
        ForeignKey("content_packages.id", ondelete="RESTRICT"), nullable=True
    )
    experience_package_id: Mapped[int | None] = mapped_column(
        ForeignKey("experience_packages.id", ondelete="RESTRICT"), nullable=True
    )
    planned_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="planned", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    content_package: Mapped["ContentPackage | None"] = relationship()
    experience_package: Mapped["ExperiencePackage | None"] = relationship()
