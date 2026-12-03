from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.errors import ConflictError, NotFoundError
from app.models.content import ContentPackage, Publication
from app.models.content_planner import ContentScheduleEntry
from app.models.experience import Experience
from app.models.experience_content import ExperiencePackage, ExperiencePublication
from app.models.lesson import Lesson
from app.schemas.planner import (
    ContentPlannerRead,
    ContentPublicationHistoryRead,
    ContentScheduleCreate,
    ContentScheduleEntryRead,
    ContentScheduleUpdate,
    SchedulePackageOption,
)


class ContentPlannerService:
    def __init__(self, session: Session):
        self.session = session

    def read(self) -> ContentPlannerRead:
        entries = self.session.scalars(
            select(ContentScheduleEntry)
            .options(
                joinedload(ContentScheduleEntry.content_package).joinedload(ContentPackage.lesson),
                joinedload(ContentScheduleEntry.experience_package).joinedload(ExperiencePackage.experience),
            )
            .order_by(ContentScheduleEntry.planned_date, ContentScheduleEntry.id)
        ).all()
        return ContentPlannerRead(
            available_packages=self.available_packages(),
            entries=[self.entry_read(item) for item in entries],
            publications=self.publication_history(),
        )

    def available_packages(self) -> list[SchedulePackageOption]:
        general_packages = self.session.scalars(
            select(ContentPackage)
            .join(Lesson, ContentPackage.lesson_id == Lesson.id)
            .options(joinedload(ContentPackage.lesson))
            .where(
                ContentPackage.status == "ready",
                ~select(ContentScheduleEntry.id).where(ContentScheduleEntry.content_package_id == ContentPackage.id).exists(),
            )
            .order_by(Lesson.title, ContentPackage.id)
        ).all()
        experience_packages = self.session.scalars(
            select(ExperiencePackage)
            .join(Experience, ExperiencePackage.experience_id == Experience.id)
            .options(joinedload(ExperiencePackage.experience))
            .where(
                ExperiencePackage.status == "ready",
                ~select(ContentScheduleEntry.id).where(ContentScheduleEntry.experience_package_id == ExperiencePackage.id).exists(),
            )
            .order_by(Experience.title, ExperiencePackage.id)
        ).all()
        options = [
            SchedulePackageOption(
                track="general_lesson",
                package_id=package.id,
                title=package.lesson.title,
                format="LinkedIn + X",
            )
            for package in general_packages
        ]
        options.extend(
            SchedulePackageOption(
                track="personal_experience",
                package_id=package.id,
                experience_id=package.experience_id,
                title=package.experience.title,
                format=package.format,
            )
            for package in experience_packages
        )
        return sorted(options, key=lambda item: (item.title.casefold(), item.track, item.package_id))

    @staticmethod
    def entry_read(entry: ContentScheduleEntry) -> ContentScheduleEntryRead:
        if entry.track == "general_lesson":
            package = entry.content_package
            if package is None:
                raise NotFoundError("Scheduled General Lesson package no longer exists")
            return ContentScheduleEntryRead(
                id=entry.id,
                track=entry.track,
                package_id=package.id,
                title=package.lesson.title,
                format="LinkedIn + X",
                package_status=package.status,
                planned_date=entry.planned_date,
                status=entry.status,
                notes=entry.notes,
                created_at=entry.created_at,
                updated_at=entry.updated_at,
            )
        package = entry.experience_package
        if package is None:
            raise NotFoundError("Scheduled Experience package no longer exists")
        return ContentScheduleEntryRead(
            id=entry.id,
            track=entry.track,
            package_id=package.id,
            experience_id=package.experience_id,
            title=package.experience.title,
            format=package.format,
            package_status=package.status,
            planned_date=entry.planned_date,
            status=entry.status,
            notes=entry.notes,
            created_at=entry.created_at,
            updated_at=entry.updated_at,
        )

    def publication_history(self) -> list[ContentPublicationHistoryRead]:
        general = self.session.execute(
            select(Publication, ContentPackage, Lesson)
            .join(ContentPackage, Publication.package_id == ContentPackage.id)
            .join(Lesson, ContentPackage.lesson_id == Lesson.id)
        ).all()
        personal = self.session.execute(
            select(ExperiencePublication, ExperiencePackage, Experience)
            .join(ExperiencePackage, ExperiencePublication.package_id == ExperiencePackage.id)
            .join(Experience, ExperiencePackage.experience_id == Experience.id)
        ).all()
        history = [
            ContentPublicationHistoryRead(
                track="general_lesson",
                package_id=package.id,
                title=lesson.title,
                format="LinkedIn + X",
                platform=publication.platform,
                url=publication.url,
                published_at=publication.published_at,
            )
            for publication, package, lesson in general
        ]
        history.extend(
            ContentPublicationHistoryRead(
                track="personal_experience",
                package_id=package.id,
                experience_id=package.experience_id,
                title=experience.title,
                format=package.format,
                platform=publication.platform,
                url=publication.url,
                published_at=publication.published_at,
            )
            for publication, package, experience in personal
        )
        return sorted(history, key=lambda item: (item.published_at, item.track, item.package_id), reverse=True)

    def create(self, value: ContentScheduleCreate) -> ContentScheduleEntryRead:
        if value.track == "general_lesson":
            package = self.session.get(ContentPackage, value.package_id)
            if package is None:
                raise NotFoundError(f"General Lesson package {value.package_id} does not exist")
            if package.status != "ready":
                raise ConflictError("Only Ready General Lesson packages can be scheduled")
            entry = ContentScheduleEntry(track=value.track, content_package_id=package.id, planned_date=value.planned_date, notes=value.notes)
        else:
            package = self.session.get(ExperiencePackage, value.package_id)
            if package is None:
                raise NotFoundError(f"Personal Experience package {value.package_id} does not exist")
            if package.status != "ready":
                raise ConflictError("Only Ready Personal Experience packages can be scheduled")
            entry = ContentScheduleEntry(track=value.track, experience_package_id=package.id, planned_date=value.planned_date, notes=value.notes)
        existing = self.session.scalar(
            select(ContentScheduleEntry.id).where(
                (ContentScheduleEntry.content_package_id == value.package_id)
                if value.track == "general_lesson"
                else (ContentScheduleEntry.experience_package_id == value.package_id)
            )
        )
        if existing:
            raise ConflictError("This package already has a planned date; update its existing entry")
        self.session.add(entry)
        self.session.commit()
        self.session.refresh(entry)
        return self.entry_read(entry)

    def update(self, entry_id: int, value: ContentScheduleUpdate) -> ContentScheduleEntryRead:
        entry = self._get_entry(entry_id)
        if entry.status != "planned":
            raise ConflictError("Published schedule entries are history and cannot be rescheduled")
        for field, field_value in value.model_dump(exclude_unset=True).items():
            setattr(entry, field, field_value)
        self.session.commit()
        self.session.refresh(entry)
        return self.entry_read(entry)

    def delete(self, entry_id: int) -> None:
        entry = self._get_entry(entry_id)
        if entry.status != "planned":
            raise ConflictError("Published schedule entries are retained as publication history")
        self.session.delete(entry)
        self.session.commit()

    def next_planned(self) -> ContentScheduleEntryRead | None:
        entry = self.session.scalar(
            select(ContentScheduleEntry)
            .options(
                joinedload(ContentScheduleEntry.content_package).joinedload(ContentPackage.lesson),
                joinedload(ContentScheduleEntry.experience_package).joinedload(ExperiencePackage.experience),
            )
            .where(ContentScheduleEntry.status == "planned", ContentScheduleEntry.planned_date >= date.today())
            .order_by(ContentScheduleEntry.planned_date, ContentScheduleEntry.id)
        )
        return self.entry_read(entry) if entry else None

    def _get_entry(self, entry_id: int) -> ContentScheduleEntry:
        entry = self.session.scalar(
            select(ContentScheduleEntry)
            .where(ContentScheduleEntry.id == entry_id)
            .options(
                joinedload(ContentScheduleEntry.content_package).joinedload(ContentPackage.lesson),
                joinedload(ContentScheduleEntry.experience_package).joinedload(ExperiencePackage.experience),
            )
        )
        if entry is None:
            raise NotFoundError(f"Content schedule entry {entry_id} does not exist")
        return entry
