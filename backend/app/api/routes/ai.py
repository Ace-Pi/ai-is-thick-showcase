import asyncio

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.ai import AICallLog
from app.schemas.ai import (
    AICallLogRead,
    AIProfileRead,
    AIProfileUpdate,
    LessonExtractionRequest,
    ProviderStatus,
    TaskType,
)
from app.schemas.knowledge import CandidateRead
from app.services.ai_profile_service import AIProfileService
from app.services.ai_task_service import AITaskService


router = APIRouter()


@router.get("/providers", response_model=list[ProviderStatus])
async def providers(request: Request) -> list[ProviderStatus]:
    registered = request.app.state.ai_registry.all()
    health_results = await asyncio.gather(
        *(provider.health_check() for provider in registered)
    )
    return [
        ProviderStatus(
            name=provider.name,
            configured=health.configured,
            healthy=health.healthy,
            detail=health.detail,
            models=health.models,
        )
        for provider, health in zip(registered, health_results, strict=True)
    ]


@router.get("/profiles", response_model=list[AIProfileRead])
async def profiles(
    request: Request, session: Session = Depends(get_session)
) -> list[AIProfileRead]:
    return AIProfileService(session, request.app.state.ai_registry).list()


@router.put("/profiles/{task_type}", response_model=AIProfileRead)
async def update_profile(
    task_type: TaskType,
    value: AIProfileUpdate,
    request: Request,
    session: Session = Depends(get_session),
) -> AIProfileRead:
    return AIProfileService(session, request.app.state.ai_registry).update(
        task_type, value
    )


@router.get("/logs", response_model=list[AICallLogRead])
async def logs(
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(get_session),
) -> list[AICallLogRead]:
    records = session.scalars(
        select(AICallLog).order_by(AICallLog.id.desc()).limit(limit)
    ).all()
    return [AICallLogRead.model_validate(record) for record in records]


@router.post(
    "/tasks/lesson-extraction",
    response_model=CandidateRead,
    status_code=status.HTTP_201_CREATED,
)
async def extract_lesson(
    value: LessonExtractionRequest,
    request: Request,
    session: Session = Depends(get_session),
) -> CandidateRead:
    return await AITaskService(
        session, request.app.state.ai_registry
    ).extract_lesson(value)
