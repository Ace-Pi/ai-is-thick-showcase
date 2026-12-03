from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, utc_now


class LessonCandidate(Base):
    __tablename__ = "lesson_candidates"

    id: Mapped[int] = mapped_column(primary_key=True)
    rough_text: Mapped[str] = mapped_column(Text)
    source_id: Mapped[int | None] = mapped_column(
        ForeignKey("sources.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    suggested_lesson_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True
    )
    status: Mapped[str] = mapped_column(String(40), default="pending", index=True)
    accepted_lesson_id: Mapped[int | None] = mapped_column(
        ForeignKey("lessons.id", ondelete="RESTRICT"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    source: Mapped["Source | None"] = relationship(back_populates="candidates")
    accepted_lesson: Mapped["Lesson | None"] = relationship(
        back_populates="accepted_candidates"
    )


if TYPE_CHECKING:
    from app.models.lesson import Lesson
    from app.models.source import Source
