from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, utc_now


class Lesson(Base):
    __tablename__ = "lessons"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(240))
    summary: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(120), index=True)
    project: Mapped[str | None] = mapped_column(String(240), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="unused", index=True)
    content_potential: Mapped[str] = mapped_column(String(40), default="medium")
    trying_to_do: Mapped[str | None] = mapped_column(Text, nullable=True)
    what_went_wrong: Mapped[str | None] = mapped_column(Text, nullable=True)
    what_tried: Mapped[str | None] = mapped_column(Text, nullable=True)
    what_fixed_it: Mapped[str | None] = mapped_column(Text, nullable=True)
    why_fix_worked: Mapped[str | None] = mapped_column(Text, nullable=True)
    what_learned: Mapped[str | None] = mapped_column(Text, nullable=True)
    where_used: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    evidence_strength: Mapped[str | None] = mapped_column(String(40), nullable=True)
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    series_items: Mapped[list["SeriesItem"]] = relationship(back_populates="lesson")
    evidence: Mapped[list["Evidence"]] = relationship(
        back_populates="lesson", cascade="all, delete-orphan"
    )
    accepted_candidates: Mapped[list["LessonCandidate"]] = relationship(
        back_populates="accepted_lesson"
    )

    @property
    def series_use_count(self) -> int:
        return len(self.series_items)

    @property
    def series_count(self) -> int:
        return len({item.series_id for item in self.series_items})


if TYPE_CHECKING:
    from app.models.candidate import LessonCandidate
    from app.models.evidence import Evidence
    from app.models.series import SeriesItem
