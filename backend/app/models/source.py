from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, utc_now


class Source(Base):
    __tablename__ = "sources"
    __table_args__ = (
        UniqueConstraint("type", "external_id", name="uq_source_type_external_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str] = mapped_column(String(60), index=True)
    name: Mapped[str] = mapped_column(String(240))
    external_id: Mapped[str | None] = mapped_column(String(500), nullable=True)
    last_scanned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_scanned_ref: Mapped[str | None] = mapped_column(String(240), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    evidence: Mapped[list["Evidence"]] = relationship(back_populates="source")
    candidates: Mapped[list["LessonCandidate"]] = relationship(back_populates="source")


if TYPE_CHECKING:
    from app.models.candidate import LessonCandidate
    from app.models.evidence import Evidence
