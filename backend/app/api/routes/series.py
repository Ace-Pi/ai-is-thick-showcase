from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_session
from app.schemas.series import (
    DashboardSummary,
    SeriesItemMove,
    SeriesItemCreate,
    SeriesItemRead,
    SeriesItemUpdate,
    SeriesRead,
    SeriesUpdate,
)
from app.services.series_service import SeriesService


router = APIRouter()


@router.get("/dashboard", response_model=DashboardSummary)
async def dashboard(session: Session = Depends(get_session)) -> DashboardSummary:
    return SeriesService(session).dashboard()


@router.get("", response_model=list[SeriesRead])
async def list_series(session: Session = Depends(get_session)) -> list[SeriesRead]:
    return SeriesService(session).list()


@router.get("/{series_id}", response_model=SeriesRead)
async def get_series(
    series_id: int, session: Session = Depends(get_session)
) -> SeriesRead:
    return SeriesService(session).get(series_id)


@router.patch("/{series_id}", response_model=SeriesRead)
async def update_series(
    series_id: int,
    value: SeriesUpdate,
    session: Session = Depends(get_session),
) -> SeriesRead:
    return SeriesService(session).update(series_id, value)


@router.patch("/{series_id}/items/{item_id}", response_model=SeriesItemRead)
async def update_series_item(
    series_id: int,
    item_id: int,
    value: SeriesItemUpdate,
    session: Session = Depends(get_session),
) -> SeriesItemRead:
    return SeriesService(session).update_item(series_id, item_id, value)


@router.post("/{series_id}/items", response_model=SeriesItemRead)
async def add_series_item(
    series_id: int,
    value: SeriesItemCreate,
    session: Session = Depends(get_session),
) -> SeriesItemRead:
    return SeriesService(session).add_item(series_id, value)


@router.post("/{series_id}/items/{item_id}/move", response_model=SeriesRead)
async def move_series_item(
    series_id: int,
    item_id: int,
    value: SeriesItemMove,
    session: Session = Depends(get_session),
) -> SeriesRead:
    return SeriesService(session).move(series_id, item_id, value.direction)
