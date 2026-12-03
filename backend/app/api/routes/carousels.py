import io
import zipfile

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.db import get_session
from app.api.routes.experience_content import service
from app.schemas.carousel import CarouselGenerate, CarouselRead, SlideContent, SlideOrder
from app.schemas.visual import MotifGenerateRequest
from app.services.experience_carousel_service import ExperienceCarouselService

router=APIRouter(prefix="/experience-packages/{package_id}/carousels", tags=["carousel-studio"])
def helper(request,session): return ExperienceCarouselService(service(request,session))

@router.post("/generate",response_model=CarouselRead)
async def generate(package_id:int,value:CarouselGenerate,request:Request,session:Session=Depends(get_session)):
    return await helper(request,session).generate(package_id,value)

@router.get("/{carousel_id}",response_model=CarouselRead)
async def get(package_id:int,carousel_id:int,request:Request,session:Session=Depends(get_session)):
    h=helper(request,session); return h.read(h.get(package_id,carousel_id))

@router.post("/{carousel_id}/clone",response_model=CarouselRead)
async def clone(package_id:int,carousel_id:int,request:Request,session:Session=Depends(get_session)):
    return helper(request,session).clone(package_id,carousel_id)

@router.patch("/{carousel_id}/slides/{slide_id}",response_model=CarouselRead)
async def edit(package_id:int,carousel_id:int,slide_id:int,value:SlideContent,request:Request,session:Session=Depends(get_session)):
    return helper(request,session).edit(package_id,carousel_id,slide_id,value)

@router.post("/{carousel_id}/slides/{slide_id}/regenerate",response_model=CarouselRead)
async def regenerate(package_id:int,carousel_id:int,slide_id:int,request:Request,session:Session=Depends(get_session)):
    return await helper(request,session).regenerate(package_id,carousel_id,slide_id)

@router.post("/{carousel_id}/slides/{slide_id}/motif/generate",response_model=CarouselRead)
async def generate_slide_motif(package_id:int,carousel_id:int,slide_id:int,value:MotifGenerateRequest,request:Request,session:Session=Depends(get_session)):
    return await helper(request,session).generate_motif(package_id,carousel_id,slide_id,value)

@router.get("/{carousel_id}/slides/{slide_id}/motif/generations/{generation_id}")
async def slide_motif_generation(package_id:int,carousel_id:int,slide_id:int,generation_id:str,request:Request,session:Session=Depends(get_session)):
    return helper(request,session).motif_generation(package_id,carousel_id,slide_id,generation_id)

@router.get("/{carousel_id}/slides/{slide_id}/motif/generations/{generation_id}/image")
async def slide_motif_generation_image(package_id:int,carousel_id:int,slide_id:int,generation_id:str,request:Request,session:Session=Depends(get_session)):
    path=helper(request,session).motif_generation_image(package_id,carousel_id,slide_id,generation_id)
    return Response(path.read_bytes(),media_type="image/png")

@router.get("/{carousel_id}/slides/{slide_id}/motif/generations/{generation_id}/download")
async def download_slide_motif_generation(package_id:int,carousel_id:int,slide_id:int,generation_id:str,request:Request,session:Session=Depends(get_session)):
    h=helper(request,session)
    h.motif_generation(package_id,carousel_id,slide_id,generation_id)
    archive=h.config.data_path/"motif_generations"/generation_id
    output=io.BytesIO()
    with zipfile.ZipFile(output,"w",compression=zipfile.ZIP_DEFLATED) as bundle:
        for file in sorted(archive.iterdir()):
            if file.is_file() and file.suffix in {".json",".svg",".png"}:
                bundle.write(file,file.name)
    return Response(output.getvalue(),media_type="application/zip",headers={"Content-Disposition":f'attachment; filename="motif-{generation_id}.zip"'})

@router.post("/{carousel_id}/slides",response_model=CarouselRead)
async def add(package_id:int,carousel_id:int,value:SlideContent,request:Request,session:Session=Depends(get_session)):
    return helper(request,session).add(package_id,carousel_id,value)

@router.delete("/{carousel_id}/slides/{slide_id}",response_model=CarouselRead)
async def remove(package_id:int,carousel_id:int,slide_id:int,request:Request,session:Session=Depends(get_session)):
    return helper(request,session).remove(package_id,carousel_id,slide_id)

@router.put("/{carousel_id}/order",response_model=CarouselRead)
async def order(package_id:int,carousel_id:int,value:SlideOrder,request:Request,session:Session=Depends(get_session)):
    return helper(request,session).order(package_id,carousel_id,value.slide_ids)

@router.post("/{carousel_id}/outline/approve",response_model=CarouselRead)
async def approve_outline(package_id:int,carousel_id:int,request:Request,session:Session=Depends(get_session)):
    return helper(request,session).approve_outline(package_id,carousel_id)

@router.post("/{carousel_id}/slides/{slide_id}/approve",response_model=CarouselRead)
async def approve_slide(package_id:int,carousel_id:int,slide_id:int,request:Request,session:Session=Depends(get_session)):
    return helper(request,session).approve_slide(package_id,carousel_id,slide_id)

@router.post("/{carousel_id}/approve",response_model=CarouselRead)
async def approve(package_id:int,carousel_id:int,request:Request,session:Session=Depends(get_session)):
    return helper(request,session).approve(package_id,carousel_id)

@router.get("/{carousel_id}/slides/{slide_id}/preview")
async def preview(package_id:int,carousel_id:int,slide_id:int,request:Request,session:Session=Depends(get_session)):
    return Response(helper(request,session).preview(package_id,carousel_id,slide_id),media_type="image/png")

@router.post("/{carousel_id}/render",response_model=CarouselRead)
async def render(package_id:int,carousel_id:int,request:Request,session:Session=Depends(get_session)):
    return helper(request,session).render_all(package_id,carousel_id)

@router.post("/{carousel_id}/export",response_model=CarouselRead)
async def export(package_id:int,carousel_id:int,request:Request,session:Session=Depends(get_session)):
    return helper(request,session).export(package_id,carousel_id)

@router.get("/{carousel_id}/download/{filename}")
async def download(package_id:int,carousel_id:int,filename:str,request:Request,session:Session=Depends(get_session)):
    path=helper(request,session).download(package_id,carousel_id,filename)
    mime={".pdf":"application/pdf",".zip":"application/zip",".txt":"text/plain",".png":"image/png"}[path.suffix]
    return FileResponse(path,media_type=mime,filename=path.name)
