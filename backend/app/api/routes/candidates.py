from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.db import get_session
from app.schemas.knowledge import (
    CandidateAccept,
    CandidateCreate,
    CandidateRead,
    CandidateStatus,
    CandidateUpdate,
    LessonRead,
)
from app.services.candidate_service import CandidateService


router = APIRouter()


@router.get("", response_model=list[CandidateRead])
async def list_candidates(
    candidate_status: CandidateStatus = Query(default="pending", alias="status"),
    session: Session = Depends(get_session),
) -> list[CandidateRead]:
    return CandidateService(session).list(candidate_status)


@router.post("", response_model=CandidateRead, status_code=status.HTTP_201_CREATED)
async def create_candidate(
    value: CandidateCreate, session: Session = Depends(get_session)
) -> CandidateRead:
    return CandidateService(session).create(value)


@router.patch("/{candidate_id}", response_model=CandidateRead)
async def update_candidate(
    candidate_id: int,
    value: CandidateUpdate,
    session: Session = Depends(get_session),
) -> CandidateRead:
    return CandidateService(session).update(candidate_id, value)


@router.post("/{candidate_id}/accept", response_model=LessonRead)
async def accept_candidate(
    candidate_id: int,
    value: CandidateAccept,
    session: Session = Depends(get_session),
) -> LessonRead:
    return CandidateService(session).accept(candidate_id, value)


@router.post("/{candidate_id}/dismiss", response_model=CandidateRead)
async def dismiss_candidate(
    candidate_id: int, session: Session = Depends(get_session)
) -> CandidateRead:
    return CandidateService(session).dismiss(candidate_id)
