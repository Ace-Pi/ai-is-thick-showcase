from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.db import get_session
from app.schemas.settings import BrandSettings, SettingsResponse, StorageSettings
from app.services.settings_service import SettingsService


router = APIRouter()


def _service(request: Request, session: Session) -> SettingsService:
    return SettingsService(session, request.app.state.config)


@router.get("", response_model=SettingsResponse)
async def get_settings(
    request: Request, session: Session = Depends(get_session)
) -> SettingsResponse:
    return _service(request, session).get_all()


@router.put("/brand", response_model=BrandSettings)
async def update_brand(
    value: BrandSettings,
    request: Request,
    session: Session = Depends(get_session),
) -> BrandSettings:
    return _service(request, session).save_brand(value)


@router.put("/storage", response_model=StorageSettings)
async def update_storage(
    value: StorageSettings,
    request: Request,
    session: Session = Depends(get_session),
) -> StorageSettings:
    return _service(request, session).save_storage(value)
