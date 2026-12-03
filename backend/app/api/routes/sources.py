from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.db import get_session
from app.schemas.knowledge import SourceCreate, SourceRead, SourceUpdate
from app.services.source_service import SourceService


router = APIRouter()


@router.get("", response_model=list[SourceRead])
async def list_sources(session: Session = Depends(get_session)) -> list[SourceRead]:
    return SourceService(session).list()


@router.post("", response_model=SourceRead, status_code=status.HTTP_201_CREATED)
async def create_source(
    value: SourceCreate, session: Session = Depends(get_session)
) -> SourceRead:
    return SourceService(session).create(value)


@router.patch("/{source_id}", response_model=SourceRead)
async def update_source(
    source_id: int,
    value: SourceUpdate,
    session: Session = Depends(get_session),
) -> SourceRead:
    return SourceService(session).update(source_id, value)


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(
    source_id: int, session: Session = Depends(get_session)
) -> Response:
    SourceService(session).delete(source_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
