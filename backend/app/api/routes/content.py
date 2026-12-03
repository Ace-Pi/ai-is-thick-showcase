from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db import get_session
from app.schemas.content import (
    AngleSelectionUpdate,
    ContentBriefUpdate,
    ContentPackageCreate,
    ContentPackageRead,
    ContentPackageSummary,
    DraftGenerationRequest,
    PlatformDraftUpdate,
    PublicationCreate,
    VisualSelectionUpdate,
)
from app.services.content_service import ContentService
from app.schemas.visual import MotifGenerateRequest, PosterExportRead, PosterExportRequest, PosterSize, VisualConceptUpdate
from app.schemas.ai import VisualCopyOptions
from app.services.visual_service import VisualService


router = APIRouter()


def _service(request: Request, session: Session) -> ContentService:
    return ContentService(session, request.app.state.ai_registry, request.app.state.config)


def _visual_service(request: Request, session: Session) -> VisualService:
    return VisualService(session, request.app.state.ai_registry, request.app.state.config)


@router.get("/packages", response_model=list[ContentPackageSummary])
async def list_packages(
    request: Request,
    status_filter: str | None = Query(default=None, alias="status"),
    series_id: int | None = Query(default=None, gt=0),
    platform: str | None = Query(default=None),
    session: Session = Depends(get_session),
) -> list[ContentPackageSummary]:
    return _service(request, session).list(
        status=status_filter, series_id=series_id, platform=platform
    )


@router.post(
    "/packages", response_model=ContentPackageRead, status_code=status.HTTP_201_CREATED
)
async def create_package(
    value: ContentPackageCreate,
    request: Request,
    session: Session = Depends(get_session),
) -> ContentPackageRead:
    return _service(request, session).create(value)


@router.get("/packages/{package_id}", response_model=ContentPackageRead)
async def get_package(
    package_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> ContentPackageRead:
    return _service(request, session).get(package_id)


@router.post("/packages/{package_id}/angles/generate", response_model=ContentPackageRead)
async def generate_angles(
    package_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> ContentPackageRead:
    return await _service(request, session).generate_angles(package_id)


@router.patch(
    "/packages/{package_id}/angles/{angle_set_id}", response_model=ContentPackageRead
)
async def select_angle(
    package_id: int,
    angle_set_id: int,
    value: AngleSelectionUpdate,
    request: Request,
    session: Session = Depends(get_session),
) -> ContentPackageRead:
    return _service(request, session).select_angle(package_id, angle_set_id, value)


@router.post(
    "/packages/{package_id}/angles/{angle_set_id}/approve",
    response_model=ContentPackageRead,
)
async def approve_angle(
    package_id: int,
    angle_set_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> ContentPackageRead:
    return _service(request, session).approve_angle(package_id, angle_set_id)


@router.post("/packages/{package_id}/briefs/generate", response_model=ContentPackageRead)
async def generate_brief(
    package_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> ContentPackageRead:
    return await _service(request, session).generate_brief(package_id)


@router.patch(
    "/packages/{package_id}/briefs/{brief_id}", response_model=ContentPackageRead
)
async def update_brief(
    package_id: int,
    brief_id: int,
    value: ContentBriefUpdate,
    request: Request,
    session: Session = Depends(get_session),
) -> ContentPackageRead:
    return _service(request, session).update_brief(package_id, brief_id, value)


@router.post(
    "/packages/{package_id}/briefs/{brief_id}/approve",
    response_model=ContentPackageRead,
)
async def approve_brief(
    package_id: int,
    brief_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> ContentPackageRead:
    return _service(request, session).approve_brief(package_id, brief_id)


@router.post("/packages/{package_id}/drafts/generate", response_model=ContentPackageRead)
async def generate_drafts(
    package_id: int,
    value: DraftGenerationRequest,
    request: Request,
    session: Session = Depends(get_session),
) -> ContentPackageRead:
    return await _service(request, session).generate_drafts(package_id, value)


@router.patch(
    "/packages/{package_id}/drafts/{draft_id}", response_model=ContentPackageRead
)
async def update_draft(
    package_id: int,
    draft_id: int,
    value: PlatformDraftUpdate,
    request: Request,
    session: Session = Depends(get_session),
) -> ContentPackageRead:
    return _service(request, session).update_draft(package_id, draft_id, value)


@router.post(
    "/packages/{package_id}/drafts/{draft_id}/approve",
    response_model=ContentPackageRead,
)
async def approve_draft(
    package_id: int,
    draft_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> ContentPackageRead:
    return _service(request, session).approve_draft(package_id, draft_id)


@router.post("/packages/{package_id}/approve", response_model=ContentPackageRead)
async def approve_package(
    package_id: int, request: Request, session: Session = Depends(get_session)
) -> ContentPackageRead:
    return _service(request, session).approve_package(package_id)


@router.patch("/packages/{package_id}/selected-visual", response_model=ContentPackageRead)
async def select_final_visual(
    package_id: int,
    value: VisualSelectionUpdate,
    request: Request,
    session: Session = Depends(get_session),
) -> ContentPackageRead:
    return _service(request, session).select_final_visual(package_id, value)


@router.post("/packages/{package_id}/ready", response_model=ContentPackageRead)
async def mark_ready(
    package_id: int, request: Request, session: Session = Depends(get_session)
) -> ContentPackageRead:
    return _service(request, session).mark_ready(package_id)


@router.post("/packages/{package_id}/publications", response_model=ContentPackageRead)
async def record_publication(
    package_id: int,
    value: PublicationCreate,
    request: Request,
    session: Session = Depends(get_session),
) -> ContentPackageRead:
    return _service(request, session).record_publication(package_id, value)


@router.post("/packages/{package_id}/publish", response_model=ContentPackageRead)
async def mark_published(
    package_id: int, request: Request, session: Session = Depends(get_session)
) -> ContentPackageRead:
    return _service(request, session).mark_published(package_id)


@router.get("/packages/{package_id}/visual", response_model=ContentPackageRead)
async def get_visual(
    package_id: int, request: Request, session: Session = Depends(get_session)
) -> ContentPackageRead:
    return _visual_service(request, session).get_package(package_id)


@router.post("/packages/{package_id}/visual/generate", response_model=ContentPackageRead)
async def generate_visual(
    package_id: int, request: Request, session: Session = Depends(get_session)
) -> ContentPackageRead:
    return await _visual_service(request, session).generate(package_id)


@router.patch("/packages/{package_id}/visual/{concept_id}", response_model=ContentPackageRead)
async def update_visual(
    package_id: int,
    concept_id: int,
    value: VisualConceptUpdate,
    request: Request,
    session: Session = Depends(get_session),
) -> ContentPackageRead:
    return _visual_service(request, session).update(package_id, concept_id, value)


@router.post("/packages/{package_id}/visual/{concept_id}/duplicate", response_model=ContentPackageRead)
async def duplicate_visual(
    package_id: int,
    concept_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> ContentPackageRead:
    return _visual_service(request, session).duplicate(package_id, concept_id)


@router.post("/packages/{package_id}/visual/{concept_id}/motif/generate", response_model=ContentPackageRead)
async def generate_motif(
    package_id: int,
    concept_id: int,
    value: MotifGenerateRequest,
    request: Request,
    session: Session = Depends(get_session),
) -> ContentPackageRead:
    return await _visual_service(request, session).generate_motif(package_id, concept_id, value)


@router.get("/packages/{package_id}/visual/{concept_id}/motif/generations/{generation_id}")
async def get_motif_generation(
    package_id: int, concept_id: int, generation_id: str,
    request: Request, session: Session = Depends(get_session),
) -> dict:
    return _visual_service(request, session).motif_generation(package_id, concept_id, generation_id)


@router.get("/packages/{package_id}/visual/{concept_id}/motif/generations/{generation_id}/image")
async def get_motif_generation_image(
    package_id: int, concept_id: int, generation_id: str,
    request: Request, session: Session = Depends(get_session),
) -> Response:
    service = _visual_service(request, session)
    service.motif_generation(package_id, concept_id, generation_id)
    path = service.creative_motif_image(generation_id)
    return Response(path.read_bytes(), media_type="image/png")


@router.get("/packages/{package_id}/visual/{concept_id}/motif/generations/{generation_id}/download")
async def download_motif_generation(
    package_id: int, concept_id: int, generation_id: str,
    request: Request, session: Session = Depends(get_session),
) -> Response:
    archive = _visual_service(request, session).motif_generation_zip(package_id, concept_id, generation_id)
    return Response(archive, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="motif-{generation_id}.zip"'})


@router.post("/packages/{package_id}/visual/{concept_id}/copy-options/generate", response_model=VisualCopyOptions)
async def generate_copy_options(
    package_id: int, concept_id: int, request: Request, session: Session = Depends(get_session)
) -> VisualCopyOptions:
    return await _visual_service(request, session).generate_copy_options(package_id, concept_id)


@router.post("/packages/{package_id}/visual/{concept_id}/approve", response_model=ContentPackageRead)
async def approve_visual(
    package_id: int, concept_id: int, request: Request, session: Session = Depends(get_session)
) -> ContentPackageRead:
    return _visual_service(request, session).approve(package_id, concept_id)


@router.get("/packages/{package_id}/poster/preview")
async def preview_poster(
    package_id: int,
    request: Request,
    size: PosterSize = "1080x1350",
    visual_concept_id: int | None = Query(default=None, gt=0),
    session: Session = Depends(get_session),
) -> Response:
    content = _visual_service(request, session).preview(package_id, size, visual_concept_id)
    return Response(content=content, media_type="image/png")


@router.post("/packages/{package_id}/poster/export", response_model=PosterExportRead)
async def export_poster(
    package_id: int,
    value: PosterExportRequest,
    request: Request,
    session: Session = Depends(get_session),
):
    return _visual_service(request, session).export(package_id, value.size, value.visual_concept_id)


@router.get("/packages/{package_id}/poster/exports/{export_id}/download")
async def download_poster(
    package_id: int, export_id: int, request: Request, session: Session = Depends(get_session)
) -> FileResponse:
    export = _visual_service(request, session).export_path(package_id, export_id)
    return FileResponse(export, media_type="image/png", filename=export.name)
