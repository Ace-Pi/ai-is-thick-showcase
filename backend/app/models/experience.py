from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, utc_now


class Experience(Base):
    __tablename__ = "experiences"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(240))
    project: Mapped[str | None] = mapped_column(String(240), nullable=True, index=True)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    what_i_was_trying_to_do: Mapped[str | None] = mapped_column(Text, nullable=True)
    what_went_wrong: Mapped[str | None] = mapped_column(Text, nullable=True)
    what_i_tried: Mapped[str | None] = mapped_column(Text, nullable=True)
    what_fixed_it: Mapped[str | None] = mapped_column(Text, nullable=True)
    why_fix_worked: Mapped[str | None] = mapped_column(Text, nullable=True)
    what_i_learned: Mapped[str | None] = mapped_column(Text, nullable=True)
    where_used: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    evidence_strength: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    evidence: Mapped[list["ExperienceEvidence"]] = relationship(back_populates="experience", cascade="all, delete-orphan")
    lesson_links: Mapped[list["ExperienceLessonLink"]] = relationship(back_populates="experience", cascade="all, delete-orphan")


class ExperienceEvidence(Base):
    __tablename__ = "experience_evidence"

    id: Mapped[int] = mapped_column(primary_key=True)
    experience_id: Mapped[int] = mapped_column(ForeignKey("experiences.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(60), index=True)
    title: Mapped[str] = mapped_column(String(240))
    reference: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    commit_sha: Mapped[str | None] = mapped_column(String(80), nullable=True)
    file_path: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    experience: Mapped[Experience] = relationship(back_populates="evidence")


class ExperienceLessonLink(Base):
    __tablename__ = "experience_lesson_links"
    __table_args__ = (UniqueConstraint("experience_id", "lesson_id", name="uq_experience_lesson_link"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    experience_id: Mapped[int] = mapped_column(ForeignKey("experiences.id", ondelete="CASCADE"), index=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id", ondelete="RESTRICT"), index=True)
    relationship_type: Mapped[str] = mapped_column(String(40))

    experience: Mapped[Experience] = relationship(back_populates="lesson_links")
    lesson: Mapped["Lesson"] = relationship()


if TYPE_CHECKING:
    from app.models.lesson import Lesson
