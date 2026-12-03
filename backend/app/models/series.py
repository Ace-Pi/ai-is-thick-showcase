from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, utc_now


class Series(Base):
    __tablename__ = "series"
    __table_args__ = (UniqueConstraint("name", "season", name="uq_series_name_season"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(240))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    season: Mapped[int]
    status: Mapped[str] = mapped_column(String(40), default="planned")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )

    items: Mapped[list["SeriesItem"]] = relationship(
        back_populates="series", cascade="all, delete-orphan"
    )


class SeriesItem(Base):
    __tablename__ = "series_items"
    __table_args__ = (
        UniqueConstraint("series_id", "position", name="uq_series_item_position"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    series_id: Mapped[int] = mapped_column(
        ForeignKey("series.id", ondelete="CASCADE"), index=True
    )
    lesson_id: Mapped[int] = mapped_column(
        ForeignKey("lessons.id", ondelete="RESTRICT"), index=True
    )
    position: Mapped[int]
    working_title: Mapped[str] = mapped_column(String(240))
    status: Mapped[str] = mapped_column(String(40), default="planned")

    series: Mapped[Series] = relationship(back_populates="items")
    lesson: Mapped["Lesson"] = relationship(back_populates="series_items")


if TYPE_CHECKING:
    from app.models.lesson import Lesson
