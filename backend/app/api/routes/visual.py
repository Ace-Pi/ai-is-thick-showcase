import json

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db import get_session
from app.schemas.visual import AssetCreate, AssetRead, AssetType, AssetUpdate, PosterTemplateRead
from app.services.asset_service import AssetService


router = APIRouter()


def _service(request: Request, session: Session) -> AssetService:
    return AssetService(session, request.app.state.config)


@router.get("/assets", response_model=list[AssetRead])
async def list_assets(
    request: Request,
    asset_type: AssetType | None = Query(default=None, alias="type"),
    category: str | None = None,
    tag: str | None = None,
    approved: bool | None = None,
    session: Session = Depends(get_session),
) -> list[AssetRead]:
    return _service(request, session).list_assets(
        asset_type=asset_type, category=category, tag=tag, approved=approved
    )


@router.get("/assets/{asset_id}", response_model=AssetRead)
async def get_asset(
    asset_id: int, request: Request, session: Session = Depends(get_session)
) -> AssetRead:
    return _service(request, session).get_asset(asset_id)


@router.get("/assets/{asset_id}/image", response_class=FileResponse)
async def get_asset_image(
    asset_id: int, request: Request, session: Session = Depends(get_session)
) -> FileResponse:
    return FileResponse(_service(request, session).image_path(asset_id))


@router.post("/assets", response_model=AssetRead, status_code=status.HTTP_201_CREATED)
async def create_asset(
    value: AssetCreate, request: Request, session: Session = Depends(get_session)
) -> AssetRead:
    return _service(request, session).create(value)


@router.patch("/assets/{asset_id}", response_model=AssetRead)
async def update_asset(
    asset_id: int,
    value: AssetUpdate,
    request: Request,
    session: Session = Depends(get_session),
) -> AssetRead:
    return _service(request, session).update(asset_id, value)


@router.post("/assets/{asset_id}/approve", response_model=AssetRead)
async def approve_asset(
    asset_id: int, request: Request, session: Session = Depends(get_session)
) -> AssetRead:
    return _service(request, session).approve(asset_id)


@router.delete("/assets/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_asset(
    asset_id: int, request: Request, session: Session = Depends(get_session)
) -> None:
    _service(request, session).delete(asset_id)


@router.post("/assets/upload", response_model=AssetRead, status_code=status.HTTP_201_CREATED)
async def upload_asset(
    request: Request,
    file: UploadFile = File(...),
    name: str = Form(...),
    asset_type: AssetType = Form("robot", alias="type"),
    category: str = Form("manual"),
    tags: str = Form(""),
    metadata_json: str = Form("{}"),
    session: Session = Depends(get_session),
) -> AssetRead:
    try:
        metadata = json.loads(metadata_json)
    except json.JSONDecodeError as error:
        from app.errors import ConflictError

        raise ConflictError("metadata_json must be valid JSON") from error
    if not isinstance(metadata, dict):
        from app.errors import ConflictError

        raise ConflictError("metadata_json must be a JSON object")
    content = await file.read()
    return _service(request, session).upload(
        name=name,
        asset_type=asset_type,
        category=category,
        tags=[item.strip() for item in tags.split(",") if item.strip()],
        metadata_json=metadata,
        filename=file.filename or "asset.png",
        content=content,
    )


@router.get("/poster-templates", response_model=list[PosterTemplateRead])
async def list_poster_templates(
    request: Request,
    active: bool | None = True,
    session: Session = Depends(get_session),
) -> list[PosterTemplateRead]:
    return _service(request, session).list_templates(active=active)


@router.get("/poster-templates/{template_id}", response_model=PosterTemplateRead)
async def get_poster_template(
    template_id: int, request: Request, session: Session = Depends(get_session)
) -> PosterTemplateRead:
    return _service(request, session).get_template(template_id)
