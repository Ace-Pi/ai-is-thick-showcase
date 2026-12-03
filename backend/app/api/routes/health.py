from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import database_is_available, get_session
from app.models.lesson import Lesson
from app.models.series import Series, SeriesItem
from app.models.setting import AppSetting
from app.schemas.common import BootstrapStatus, HealthResponse
from app.services.settings_service import BRAND_SECTION


router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    database_is_available(request.app.state.db.engine)
    return HealthResponse(
        status="ok",
        version=request.app.state.config.app_version,
        database="ok",
    )


@router.get("/bootstrap/status", response_model=BootstrapStatus)
async def bootstrap_status(session: Session = Depends(get_session)) -> BootstrapStatus:
    return BootstrapStatus(
        lesson_count=session.scalar(select(func.count(Lesson.id))) or 0,
        series_count=session.scalar(select(func.count(Series.id))) or 0,
        series_item_count=session.scalar(select(func.count(SeriesItem.id))) or 0,
        brand_configured=session.get(AppSetting, BRAND_SECTION) is not None,
    )
