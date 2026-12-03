from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import FileResponse
import io
import zipfile
from sqlalchemy.orm import Session
from app.db import get_session
from app.schemas.experience_content import CaptionContent, ExperiencePackageRead, ExperiencePublicationCreate, OutlineUpdate, PackageCreate, QuestionResponse, StoryReviewRead
from app.schemas.visual import MotifGenerateRequest, VisualConceptUpdate
from app.services.experience_content_service import ExperienceContentService

router = APIRouter()

def service(request: Request, session: Session):
    return ExperienceContentService(session, request.app.state.ai_registry, request.app.state.config)

@router.get("/experiences/{experience_id}/story-reviews", response_model=list[StoryReviewRead])
async def reviews(experience_id: int, request: Request, session: Session = Depends(get_session)):
    return service(request, session).reviews(experience_id)

@router.post("/experiences/{experience_id}/story-reviews", response_model=StoryReviewRead)
async def review(experience_id: int, request: Request, session: Session = Depends(get_session)):
    return await service(request, session).review(experience_id)

@router.patch("/experiences/{experience_id}/story-reviews/{review_id}/questions/{index}", response_model=StoryReviewRead)
async def answer(experience_id: int, review_id: int, index: int, value: QuestionResponse, request: Request, session: Session = Depends(get_session)):
    return service(request, session).answer(experience_id, review_id, index, value)

@router.get("/experiences/{experience_id}/packages", response_model=list[ExperiencePackageRead])
async def packages(experience_id: int, request: Request, session: Session = Depends(get_session)):
    return service(request, session).packages(experience_id)

@router.post("/experiences/{experience_id}/packages", response_model=ExperiencePackageRead, status_code=201)
async def create(experience_id: int, value: PackageCreate, request: Request, session: Session = Depends(get_session)):
    return service(request, session).create(experience_id, value.format)

@router.get("/experience-packages/{package_id}", response_model=ExperiencePackageRead)
async def get(package_id: int, request: Request, session: Session = Depends(get_session)):
    helper=service(request, session); return helper.read(helper.get(package_id))

@router.delete("/experience-packages/{package_id}", status_code=204)
async def delete_draft_carousel_package(package_id: int, request: Request, session: Session = Depends(get_session)):
    service(request, session).delete_draft_carousel_package(package_id)
    return Response(status_code=204)

@router.patch("/experience-packages/{package_id}/outline", response_model=ExperiencePackageRead)
async def outline(package_id: int, value: OutlineUpdate, request: Request, session: Session = Depends(get_session)):
    return service(request, session).outline(package_id, value.outline)

@router.post("/experience-packages/{package_id}/outline/generate", response_model=OutlineUpdate)
async def generate_outline(package_id: int, request: Request, session: Session = Depends(get_session)):
    return await service(request, session).generate_outline(package_id)

@router.post("/experience-packages/{package_id}/captions/generate", response_model=ExperiencePackageRead)
async def caption(package_id: int, request: Request, session: Session = Depends(get_session)):
    return await service(request, session).generate_caption(package_id)

@router.patch("/experience-packages/{package_id}/captions/{version_id}", response_model=ExperiencePackageRead)
async def edit_caption(package_id: int, version_id: int, value: CaptionContent, request: Request, session: Session = Depends(get_session)):
    return service(request, session).edit_caption(package_id, version_id, value)

@router.post("/experience-packages/{package_id}/captions/{version_id}/approve", response_model=ExperiencePackageRead)
async def approve_caption(package_id: int, version_id: int, request: Request, session: Session = Depends(get_session)):
    return service(request, session).approve_caption(package_id, version_id)

@router.post("/experience-packages/{package_id}/posters/generate", response_model=ExperiencePackageRead)
async def poster(package_id: int, request: Request, session: Session = Depends(get_session)):
    return await service(request, session).generate_poster(package_id)

@router.patch("/experience-packages/{package_id}/posters/{version_id}", response_model=ExperiencePackageRead)
async def edit_poster(package_id: int, version_id: int, value: VisualConceptUpdate, request: Request, session: Session = Depends(get_session)):
    return service(request, session).edit_poster(package_id, version_id, value)

@router.post("/experience-packages/{package_id}/posters/{version_id}/approve", response_model=ExperiencePackageRead)
async def approve_poster(package_id: int, version_id: int, request: Request, session: Session = Depends(get_session)):
    return service(request, session).approve_poster(package_id, version_id)

@router.post("/experience-packages/{package_id}/posters/{version_id}/motif/generate", response_model=ExperiencePackageRead)
async def motif(package_id: int, version_id: int, value: MotifGenerateRequest, request: Request, session: Session = Depends(get_session)):
    return await service(request, session).generate_motif(package_id, version_id, value)

@router.get("/experience-packages/{package_id}/posters/{version_id}/motif/generations/{generation_id}")
async def motif_generation(package_id: int, version_id: int, generation_id: str, request: Request, session: Session = Depends(get_session)):
    return service(request, session).motif_generation(package_id, version_id, generation_id)

@router.get("/experience-packages/{package_id}/posters/{version_id}/motif/generations/{generation_id}/image")
async def motif_generation_image(package_id: int, version_id: int, generation_id: str, request: Request, session: Session = Depends(get_session)):
    return Response(service(request, session).motif_generation_image(package_id, version_id, generation_id).read_bytes(), media_type="image/png")

@router.get("/experience-packages/{package_id}/posters/{version_id}/motif/generations/{generation_id}/download")
async def motif_generation_download(package_id: int, version_id: int, generation_id: str, request: Request, session: Session = Depends(get_session)):
    helper = service(request, session)
    helper.motif_generation(package_id, version_id, generation_id)
    archive = helper.config.data_path / "motif_generations" / generation_id
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for file in sorted(archive.iterdir()):
            if file.is_file() and file.suffix in {".json", ".svg", ".png"}:
                bundle.write(file, file.name)
    return Response(output.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="motif-{generation_id}.zip"'})

@router.get("/experience-packages/{package_id}/posters/{version_id}/preview")
async def preview(package_id: int, version_id: int, request: Request, session: Session = Depends(get_session)):
    return Response(service(request, session).preview(package_id, version_id), media_type="image/png")

@router.post("/experience-packages/{package_id}/posters/{version_id}/export", response_model=ExperiencePackageRead)
async def export(package_id: int, version_id: int, request: Request, session: Session = Depends(get_session)):
    return service(request, session).export(package_id, version_id)

@router.get("/experience-packages/{package_id}/posters/{version_id}/download")
async def download(package_id: int, version_id: int, request: Request, session: Session = Depends(get_session)):
    path=service(request, session).download(package_id, version_id)
    return FileResponse(path, media_type="image/png", filename=path.name)

@router.post("/experience-packages/{package_id}/approve", response_model=ExperiencePackageRead)
async def approve_package(package_id: int, request: Request, session: Session = Depends(get_session)):
    return service(request, session).approve_package(package_id)

@router.post("/experience-packages/{package_id}/ready", response_model=ExperiencePackageRead)
async def mark_package_ready(package_id: int, request: Request, session: Session = Depends(get_session)):
    return service(request, session).mark_ready(package_id)

@router.post("/experience-packages/{package_id}/publications", response_model=ExperiencePackageRead)
async def record_package_publication(package_id: int, value: ExperiencePublicationCreate, request: Request, session: Session = Depends(get_session)):
    return service(request, session).record_publication(package_id, value)

@router.post("/experience-packages/{package_id}/publish", response_model=ExperiencePackageRead)
async def publish_package(package_id: int, request: Request, session: Session = Depends(get_session)):
    return service(request, session).mark_published(package_id)
