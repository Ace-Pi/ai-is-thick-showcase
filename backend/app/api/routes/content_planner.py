from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.db import get_session
from app.schemas.planner import ContentPlannerRead, ContentScheduleCreate, ContentScheduleEntryRead, ContentScheduleUpdate
from app.services.content_planner_service import ContentPlannerService


router = APIRouter()


@router.get("", response_model=ContentPlannerRead)
async def get_planner(session: Session = Depends(get_session)) -> ContentPlannerRead:
    return ContentPlannerService(session).read()


@router.post("/entries", response_model=ContentScheduleEntryRead, status_code=status.HTTP_201_CREATED)
async def create_entry(value: ContentScheduleCreate, session: Session = Depends(get_session)) -> ContentScheduleEntryRead:
    return ContentPlannerService(session).create(value)


@router.patch("/entries/{entry_id}", response_model=ContentScheduleEntryRead)
async def update_entry(entry_id: int, value: ContentScheduleUpdate, session: Session = Depends(get_session)) -> ContentScheduleEntryRead:
    return ContentPlannerService(session).update(entry_id, value)


@router.delete("/entries/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_entry(entry_id: int, session: Session = Depends(get_session)) -> Response:
    ContentPlannerService(session).delete(entry_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
