import re
import unicodedata
import json

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.ai.registry import ProviderRegistry
from app.errors import ConflictError, NotFoundError
from app.models.evidence import Evidence
from app.models.lesson import Lesson
from app.models.series import Series, SeriesItem
from app.models.source import Source
from app.schemas.knowledge import (
    EvidenceCreate,
    EvidenceRead,
    EvidenceUpdate,
    LessonCreate,
    LessonDetail,
    LessonList,
    LessonRead,
    LessonSeriesUse,
    LessonStructureSuggestion,
    LessonUpdate,
)
from app.services.ai_service import AIService


class LessonService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list(
        self,
        *,
        query: str | None = None,
        status: str | None = None,
        category: str | None = None,
        project: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> LessonList:
        filters = []
        if query:
            pattern = f"%{query.strip()}%"
            filters.append(
                or_(
                    Lesson.title.ilike(pattern),
                    Lesson.summary.ilike(pattern),
                    Lesson.what_learned.ilike(pattern),
                )
            )
        if status:
            if status == "archived":
                filters.append(Lesson.status == "archived")
            elif status == "used":
                filters.extend((Lesson.status != "archived", Lesson.series_items.any()))
            else:
                filters.extend((Lesson.status != "archived", ~Lesson.series_items.any()))
        else:
            filters.append(Lesson.status != "archived")
        if category:
            filters.append(Lesson.category == category)
        if project:
            filters.append(Lesson.project == project)

        total = self.session.scalar(select(func.count(Lesson.id)).where(*filters)) or 0
        lessons = self.session.scalars(
            select(Lesson)
            .where(*filters)
            .options(selectinload(Lesson.series_items))
            .order_by(Lesson.updated_at.desc(), Lesson.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return LessonList(
            items=[self._read(lesson) for lesson in lessons], total=total
        )

    def get(self, lesson_id: int) -> Lesson:
        lesson = self.session.scalar(
            select(Lesson)
            .where(Lesson.id == lesson_id)
            .options(
                selectinload(Lesson.evidence),
                selectinload(Lesson.series_items).selectinload(SeriesItem.series),
            )
        )
        if lesson is None:
            raise NotFoundError(f"Lesson {lesson_id} does not exist")
        return lesson

    def detail(self, lesson_id: int) -> LessonDetail:
        lesson = self.get(lesson_id)
        base = self._read(lesson).model_dump()
        return LessonDetail(
            **base,
            evidence=[EvidenceRead.model_validate(item) for item in lesson.evidence],
            series_uses=[
                LessonSeriesUse(
                    id=item.id,
                    series_id=item.series_id,
                    series_name=item.series.name,
                    season=item.series.season,
                    position=item.position,
                    working_title=item.working_title,
                    status=item.status,
                )
                for item in sorted(lesson.series_items, key=lambda value: value.position)
            ],
        )

    def create(self, value: LessonCreate) -> LessonRead:
        key = value.key or self.next_key(value.title)
        if self.session.scalar(select(Lesson.id).where(Lesson.key == key)):
            raise ConflictError(f"Lesson key '{key}' already exists")
        lesson = Lesson(**value.model_dump(exclude={"key"}), key=key)
        self.session.add(lesson)
        self.session.commit()
        self.session.refresh(lesson)
        return self._read(lesson)

    def update(self, lesson_id: int, value: LessonUpdate) -> LessonRead:
        lesson = self.get(lesson_id)
        for field, field_value in value.model_dump(exclude_unset=True).items():
            setattr(lesson, field, field_value)
        self.session.commit()
        self.session.refresh(lesson)
        return self._read(lesson)

    async def structure_suggestion(
        self, lesson_id: int, registry: ProviderRegistry
    ) -> LessonStructureSuggestion:
        lesson = self.get(lesson_id)
        narrative_fields = (
            "trying_to_do",
            "what_went_wrong",
            "what_tried",
            "what_fixed_it",
            "why_fix_worked",
            "what_learned",
            "where_used",
        )
        evidence = [
            {
                "type": item.type,
                "title": item.title,
                "description": item.description,
                "reference": item.reference,
                "file_path": item.file_path,
                "commit_sha": item.commit_sha,
            }
            for item in lesson.evidence
        ]
        source_context = {
            "title": lesson.title,
            "summary": lesson.summary,
            "category": lesson.category,
            "project": lesson.project,
            "trying_to_do": lesson.trying_to_do,
            "what_went_wrong": lesson.what_went_wrong,
            "what_tried": lesson.what_tried,
            "what_fixed_it": lesson.what_fixed_it,
            "why_fix_worked": lesson.why_fix_worked,
            "what_learned": lesson.what_learned,
            "where_used": lesson.where_used,
            "evidence": evidence,
        }
        suggestion = await AIService(self.session, registry).generate_structured(
            task_type="lesson_extractor",
            prompt=f"""Draft the missing narrative fields for this engineering lesson.

Use only the supplied lesson and evidence. Do not invent facts, projects, metrics,
failed attempts, fixes, or causal claims. For a field that is not supported by the
source, return null. Keep each non-null field concise and specific. This is a
suggestion for human review only; it will not be saved automatically. For every
non-null field, put one or two exact, verbatim supporting excerpts from the supplied
source in evidence_quotes under that field's name. Do not offer a field without an
exact supporting excerpt.

LESSON:
{json.dumps(source_context, sort_keys=True)}
""",
            output_model=LessonStructureSuggestion,
        )
        corpus = json.dumps(source_context, sort_keys=True).casefold()
        for field in narrative_fields:
            proposed = getattr(suggestion, field)
            quotes = suggestion.evidence_quotes.get(field, [])
            if proposed and (not quotes or not all(quote.casefold() in corpus for quote in quotes)):
                setattr(suggestion, field, None)
                suggestion.evidence_quotes.pop(field, None)
        return suggestion

    def set_archived(self, lesson_id: int, archived: bool) -> LessonRead:
        lesson = self.get(lesson_id)
        lesson.status = "archived" if archived else "unused"
        self.session.commit()
        self.session.refresh(lesson)
        return self._read(lesson)

    def _read(self, lesson: Lesson) -> LessonRead:
        """Expose usage as derived state, preserving archived lessons as archived."""
        result = LessonRead.model_validate(lesson).model_dump()
        if lesson.status != "archived":
            result["status"] = "used" if lesson.series_items else "unused"
        return LessonRead.model_validate(result)

    def add_evidence(self, lesson_id: int, value: EvidenceCreate) -> EvidenceRead:
        self.get(lesson_id)
        self._validate_source(value.source_id)
        evidence = Evidence(lesson_id=lesson_id, **value.model_dump())
        self.session.add(evidence)
        self.session.commit()
        self.session.refresh(evidence)
        return EvidenceRead.model_validate(evidence)

    def update_evidence(
        self, lesson_id: int, evidence_id: int, value: EvidenceUpdate
    ) -> EvidenceRead:
        evidence = self._get_evidence(lesson_id, evidence_id)
        if "source_id" in value.model_fields_set:
            self._validate_source(value.source_id)
        for field, field_value in value.model_dump(exclude_unset=True).items():
            setattr(evidence, field, field_value)
        self.session.commit()
        self.session.refresh(evidence)
        return EvidenceRead.model_validate(evidence)

    def delete_evidence(self, lesson_id: int, evidence_id: int) -> None:
        evidence = self._get_evidence(lesson_id, evidence_id)
        self.session.delete(evidence)
        self.session.commit()

    def next_key(self, title: str) -> str:
        normalized = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
        base = re.sub(r"[^a-z0-9]+", "-", normalized.lower()).strip("-") or "lesson"
        candidate = base[:150].rstrip("-")
        suffix = 2
        while self.session.scalar(select(Lesson.id).where(Lesson.key == candidate)):
            ending = f"-{suffix}"
            candidate = f"{base[: 160 - len(ending)].rstrip('-')}{ending}"
            suffix += 1
        return candidate

    def _get_evidence(self, lesson_id: int, evidence_id: int) -> Evidence:
        evidence = self.session.scalar(
            select(Evidence).where(
                Evidence.id == evidence_id, Evidence.lesson_id == lesson_id
            )
        )
        if evidence is None:
            raise NotFoundError(
                f"Evidence {evidence_id} does not exist for Lesson {lesson_id}"
            )
        return evidence

    def _validate_source(self, source_id: int | None) -> None:
        if source_id is not None and self.session.get(Source, source_id) is None:
            raise NotFoundError(f"Source {source_id} does not exist")
