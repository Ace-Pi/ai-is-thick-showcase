from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import ConflictError, NotFoundError
from app.models.candidate import LessonCandidate
from app.models.evidence import Evidence
from app.models.source import Source
from app.schemas.knowledge import SourceCreate, SourceRead, SourceUpdate


class SourceService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list(self) -> list[SourceRead]:
        records = self.session.scalars(select(Source).order_by(Source.name)).all()
        return [SourceRead.model_validate(source) for source in records]

    def create(self, value: SourceCreate) -> SourceRead:
        source = Source(**value.model_dump())
        self.session.add(source)
        try:
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            raise ConflictError("A Source with that type and external ID already exists") from error
        self.session.refresh(source)
        return SourceRead.model_validate(source)

    def update(self, source_id: int, value: SourceUpdate) -> SourceRead:
        source = self._get(source_id)
        for field, field_value in value.model_dump(exclude_unset=True).items():
            setattr(source, field, field_value)
        try:
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            raise ConflictError("A Source with that type and external ID already exists") from error
        self.session.refresh(source)
        return SourceRead.model_validate(source)

    def delete(self, source_id: int) -> None:
        source = self._get(source_id)
        evidence_count = self.session.scalar(
            select(func.count(Evidence.id)).where(Evidence.source_id == source_id)
        ) or 0
        candidate_count = self.session.scalar(
            select(func.count(LessonCandidate.id)).where(
                LessonCandidate.source_id == source_id
            )
        ) or 0
        if evidence_count or candidate_count:
            raise ConflictError(
                f"Source {source_id} is referenced by {evidence_count} evidence records "
                f"and {candidate_count} candidates"
            )
        self.session.delete(source)
        self.session.commit()

    def _get(self, source_id: int) -> Source:
        source = self.session.get(Source, source_id)
        if source is None:
            raise NotFoundError(f"Source {source_id} does not exist")
        return source
