from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import ConflictError, NotFoundError
from app.models.base import utc_now
from app.models.candidate import LessonCandidate
from app.models.lesson import Lesson
from app.models.source import Source
from app.schemas.knowledge import (
    CandidateAccept,
    CandidateCreate,
    CandidateRead,
    CandidateUpdate,
    LessonRead,
)
from app.services.lesson_service import LessonService


class CandidateService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list(self, status: str = "pending") -> list[CandidateRead]:
        records = self.session.scalars(
            select(LessonCandidate)
            .where(LessonCandidate.status == status)
            .order_by(LessonCandidate.created_at.desc())
        ).all()
        return [CandidateRead.model_validate(record) for record in records]

    def create(self, value: CandidateCreate) -> CandidateRead:
        self._validate_source(value.source_id)
        candidate = LessonCandidate(**value.model_dump(), status="pending")
        self.session.add(candidate)
        self.session.commit()
        self.session.refresh(candidate)
        return CandidateRead.model_validate(candidate)

    def update(self, candidate_id: int, value: CandidateUpdate) -> CandidateRead:
        candidate = self._get(candidate_id)
        self._require_pending(candidate)
        if "source_id" in value.model_fields_set:
            self._validate_source(value.source_id)
        for field, field_value in value.model_dump(exclude_unset=True).items():
            setattr(candidate, field, field_value)
        self.session.commit()
        self.session.refresh(candidate)
        return CandidateRead.model_validate(candidate)

    def accept(self, candidate_id: int, value: CandidateAccept) -> LessonRead:
        candidate = self._get(candidate_id)
        if candidate.status == "accepted" and candidate.accepted_lesson_id:
            lesson = self.session.get(Lesson, candidate.accepted_lesson_id)
            if lesson is None:
                raise ConflictError("Accepted candidate no longer references a Lesson")
            return LessonRead.model_validate(lesson)
        self._require_pending(candidate)

        lesson_service = LessonService(self.session)
        key = value.lesson.key or lesson_service.next_key(value.lesson.title)
        if self.session.scalar(select(Lesson.id).where(Lesson.key == key)):
            raise ConflictError(f"Lesson key '{key}' already exists")
        lesson = Lesson(**value.lesson.model_dump(exclude={"key"}), key=key)
        self.session.add(lesson)
        self.session.flush()
        candidate.status = "accepted"
        candidate.accepted_lesson_id = lesson.id
        candidate.reviewed_at = utc_now()
        self.session.commit()
        self.session.refresh(lesson)
        return LessonRead.model_validate(lesson)

    def dismiss(self, candidate_id: int) -> CandidateRead:
        candidate = self._get(candidate_id)
        if candidate.status == "dismissed":
            return CandidateRead.model_validate(candidate)
        self._require_pending(candidate)
        candidate.status = "dismissed"
        candidate.reviewed_at = utc_now()
        self.session.commit()
        self.session.refresh(candidate)
        return CandidateRead.model_validate(candidate)

    def _get(self, candidate_id: int) -> LessonCandidate:
        candidate = self.session.get(LessonCandidate, candidate_id)
        if candidate is None:
            raise NotFoundError(f"Lesson candidate {candidate_id} does not exist")
        return candidate

    def _require_pending(self, candidate: LessonCandidate) -> None:
        if candidate.status != "pending":
            raise ConflictError(
                f"Candidate {candidate.id} has already been {candidate.status}"
            )

    def _validate_source(self, source_id: int | None) -> None:
        if source_id is not None and self.session.get(Source, source_id) is None:
            raise NotFoundError(f"Source {source_id} does not exist")
