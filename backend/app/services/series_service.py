from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.errors import NotFoundError
from app.models.lesson import Lesson
from app.models.experience import Experience
from app.models.experience_content import ExperiencePackage
from app.models.series import Series, SeriesItem
from app.schemas.series import (
    DashboardNextItem,
    DashboardNextPost,
    DashboardSummary,
    SeriesItemRead,
    SeriesItemCreate,
    SeriesItemUpdate,
    SeriesRead,
    SeriesUpdate,
)


class SeriesService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list(self) -> list[SeriesRead]:
        records = self.session.scalars(
            select(Series)
            .options(selectinload(Series.items).selectinload(SeriesItem.lesson))
            .order_by(Series.season, Series.name)
        ).all()
        return [self._read(series) for series in records]

    def get(self, series_id: int) -> SeriesRead:
        series = self._get(series_id)
        return self._read(series)

    def update(self, series_id: int, value: SeriesUpdate) -> SeriesRead:
        series = self._get(series_id)
        for field, field_value in value.model_dump(exclude_unset=True).items():
            setattr(series, field, field_value)
        self.session.commit()
        return self.get(series_id)

    def update_item(
        self, series_id: int, item_id: int, value: SeriesItemUpdate
    ) -> SeriesItemRead:
        item = self._get_item(series_id, item_id)
        for field, field_value in value.model_dump(exclude_unset=True).items():
            setattr(item, field, field_value)
        self.session.commit()
        self.session.refresh(item)
        return SeriesItemRead.model_validate(item)

    def add_item(self, series_id: int, value: SeriesItemCreate) -> SeriesItemRead:
        series = self._get(series_id)
        lesson = self.session.get(Lesson, value.lesson_id)
        if lesson is None:
            raise NotFoundError(f"Lesson {value.lesson_id} does not exist")
        position = max((item.position for item in series.items), default=0) + 1
        item = SeriesItem(
            series_id=series.id,
            lesson_id=lesson.id,
            position=position,
            working_title=value.working_title or lesson.title,
            status="planned",
        )
        self.session.add(item)
        self.session.commit()
        self.session.refresh(item)
        return SeriesItemRead.model_validate(item)

    def move(self, series_id: int, item_id: int, direction: str) -> SeriesRead:
        item = self._get_item(series_id, item_id)
        adjacent_position = item.position - 1 if direction == "up" else item.position + 1
        adjacent = self.session.scalar(
            select(SeriesItem).where(
                SeriesItem.series_id == series_id,
                SeriesItem.position == adjacent_position,
            )
        )
        if adjacent is None:
            return self.get(series_id)

        original_position = item.position
        item.position = 0
        self.session.flush()
        adjacent.position = original_position
        self.session.flush()
        item.position = adjacent_position
        self.session.commit()
        return self.get(series_id)

    def dashboard(self) -> DashboardSummary:
        lesson_count = self.session.scalar(select(func.count(Lesson.id))) or 0
        unused = self.session.scalar(
            select(func.count(Lesson.id)).where(
                Lesson.status != "archived", ~Lesson.series_items.any()
            )
        ) or 0
        status_counts = dict(
            self.session.execute(
                select(SeriesItem.status, func.count(SeriesItem.id)).group_by(
                    SeriesItem.status
                )
            ).all()
        )
        next_item = self.session.scalar(
            select(SeriesItem)
            .where(SeriesItem.status == "planned")
            .order_by(SeriesItem.position, SeriesItem.id)
        )
        total_experiences = self.session.scalar(select(func.count(Experience.id))) or 0
        experiences_needing_review = self.session.scalar(
            select(func.count(Experience.id)).where(
                Experience.status != "archived",
                (
                    (Experience.status == "draft")
                    | Experience.evidence_strength.is_(None)
                    | Experience.evidence_strength.in_(("needs_supporting_evidence", "needs_personal_clarification"))
                ),
            )
        ) or 0
        ready_experience_posters = self.session.scalar(
            select(func.count(ExperiencePackage.id)).where(
                ExperiencePackage.status == "ready", ExperiencePackage.format == "poster"
            )
        ) or 0
        ready_experience_carousels = self.session.scalar(
            select(func.count(ExperiencePackage.id)).where(
                ExperiencePackage.status == "ready", ExperiencePackage.format == "carousel"
            )
        ) or 0
        published_experience_packages = self.session.scalar(
            select(func.count(ExperiencePackage.id)).where(ExperiencePackage.status == "published")
        ) or 0
        from app.services.content_planner_service import ContentPlannerService

        next_entry = ContentPlannerService(self.session).next_planned()
        return DashboardSummary(
            lesson_count=lesson_count,
            unused_lessons=unused,
            drafts=status_counts.get("drafting", 0),
            ready=status_counts.get("ready", 0),
            published=status_counts.get("published", 0),
            next_planned_item=(
                DashboardNextItem(
                    series_id=next_item.series_id,
                    series_item_id=next_item.id,
                    position=next_item.position,
                    working_title=next_item.working_title,
                    lesson_id=next_item.lesson_id,
                )
                if next_item
                else None
            ),
            total_experiences=total_experiences,
            experiences_needing_review=experiences_needing_review,
            ready_experience_posters=ready_experience_posters,
            ready_experience_carousels=ready_experience_carousels,
            published_experience_packages=published_experience_packages,
            next_planned_post=(
                DashboardNextPost(
                    track=next_entry.track,
                    package_id=next_entry.package_id,
                    title=next_entry.title,
                    format=next_entry.format,
                    planned_date=next_entry.planned_date,
                )
                if next_entry
                else None
            ),
        )

    def _get(self, series_id: int) -> Series:
        series = self.session.scalar(
            select(Series)
            .where(Series.id == series_id)
            .options(selectinload(Series.items).selectinload(SeriesItem.lesson))
        )
        if series is None:
            raise NotFoundError(f"Series {series_id} does not exist")
        return series

    def _get_item(self, series_id: int, item_id: int) -> SeriesItem:
        item = self.session.scalar(
            select(SeriesItem)
            .where(SeriesItem.id == item_id, SeriesItem.series_id == series_id)
            .options(selectinload(SeriesItem.lesson))
        )
        if item is None:
            raise NotFoundError(
                f"Series item {item_id} does not exist in Series {series_id}"
            )
        return item

    def _read(self, series: Series) -> SeriesRead:
        return SeriesRead.model_validate(
            {
                "id": series.id,
                "name": series.name,
                "description": series.description,
                "season": series.season,
                "status": series.status,
                "items": sorted(series.items, key=lambda item: item.position),
            }
        )
