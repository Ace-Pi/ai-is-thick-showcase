from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.db import get_session
from app.schemas.knowledge import (
    EvidenceCreate,
    EvidenceRead,
    EvidenceUpdate,
    LessonCreate,
    LessonDetail,
    LessonList,
    LessonRead,
    LessonStructureSuggestion,
    LessonStatus,
    LessonUpdate,
)
from app.services.lesson_service import LessonService


router = APIRouter()


@router.get("", response_model=LessonList)
async def list_lessons(
    q: str | None = None,
    status_filter: LessonStatus | None = Query(default=None, alias="status"),
    category: str | None = None,
    project: str | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    session: Session = Depends(get_session),
) -> LessonList:
    return LessonService(session).list(
        query=q,
        status=status_filter,
        category=category,
        project=project,
        offset=offset,
        limit=limit,
    )


@router.post("", response_model=LessonRead, status_code=status.HTTP_201_CREATED)
async def create_lesson(
    value: LessonCreate, session: Session = Depends(get_session)
) -> LessonRead:
    return LessonService(session).create(value)


@router.get("/{lesson_id}", response_model=LessonDetail)
async def get_lesson(
    lesson_id: int, session: Session = Depends(get_session)
) -> LessonDetail:
    return LessonService(session).detail(lesson_id)


@router.patch("/{lesson_id}", response_model=LessonRead)
async def update_lesson(
    lesson_id: int,
    value: LessonUpdate,
    session: Session = Depends(get_session),
) -> LessonRead:
    return LessonService(session).update(lesson_id, value)


@router.post("/{lesson_id}/structure/generate", response_model=LessonStructureSuggestion)
async def generate_lesson_structure(
    lesson_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> LessonStructureSuggestion:
    return await LessonService(session).structure_suggestion(
        lesson_id, request.app.state.ai_registry
    )


@router.post("/{lesson_id}/archive", response_model=LessonRead)
async def archive_lesson(
    lesson_id: int, session: Session = Depends(get_session)
) -> LessonRead:
    return LessonService(session).set_archived(lesson_id, True)


@router.post("/{lesson_id}/restore", response_model=LessonRead)
async def restore_lesson(
    lesson_id: int, session: Session = Depends(get_session)
) -> LessonRead:
    return LessonService(session).set_archived(lesson_id, False)


@router.post(
    "/{lesson_id}/evidence",
    response_model=EvidenceRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_evidence(
    lesson_id: int,
    value: EvidenceCreate,
    session: Session = Depends(get_session),
) -> EvidenceRead:
    return LessonService(session).add_evidence(lesson_id, value)


@router.patch("/{lesson_id}/evidence/{evidence_id}", response_model=EvidenceRead)
async def update_evidence(
    lesson_id: int,
    evidence_id: int,
    value: EvidenceUpdate,
    session: Session = Depends(get_session),
) -> EvidenceRead:
    return LessonService(session).update_evidence(lesson_id, evidence_id, value)


@router.delete(
    "/{lesson_id}/evidence/{evidence_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_evidence(
    lesson_id: int,
    evidence_id: int,
    session: Session = Depends(get_session),
) -> Response:
    LessonService(session).delete_evidence(lesson_id, evidence_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
