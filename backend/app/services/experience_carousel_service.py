from io import BytesIO
from pathlib import Path
import tempfile
import zipfile

from PIL import Image
from sqlalchemy import select

from app.errors import ConflictError, NotFoundError
from app.models.base import utc_now
from app.models.experience_carousel import ExperienceCarousel, ExperienceCarouselSlide
from app.models.experience_content import ExperienceCaptionVersion
from app.models.visual import Asset, PosterTemplate
from app.schemas.carousel import CarouselOutline, CarouselRead, SlideContent, SlideCopy, SlideRead, SlideSuggestion
from app.schemas.visual import CreativeMotif, MotifGenerateRequest, VisualConceptUpdate, VisualMotif
from app.services.ai_service import AIService
from app.services.creative_motif_service import CreativeMotifService
from app.services.image_motif_service import ImageMotifService
from app.services.motif_service import normalize_motif
from app.services.poster_service import PosterService
from app.services.visual_service import VisualService


class ExperienceCarouselService:
    def __init__(self, content_service):
        self.content = content_service
        self.session = content_service.session
        self.config = content_service.config

    def get(self, package_id, carousel_id):
        package=self.content.get(package_id)
        item=self.session.get(ExperienceCarousel, carousel_id)
        if package.format != "carousel" or item is None or item.package_id != package_id:
            raise NotFoundError("Carousel does not belong to this package")
        return item

    def slides(self, item):
        return list(self.session.scalars(select(ExperienceCarouselSlide).where(ExperienceCarouselSlide.carousel_id==item.id).order_by(ExperienceCarouselSlide.position)).all())

    def read(self, item):
        slides=self.slides(item)
        files=["carousel.pdf", "slides.zip", "caption.txt"]+[f"slide-{x.position:02d}.png" for x in slides]
        base=f"{self.config.api_prefix}/experience-packages/{item.package_id}/carousels/{item.id}/download/"
        return CarouselRead(id=item.id, package_id=item.package_id, version=item.version, title=item.title, carousel_type=item.carousel_type, status=item.status, outline_approved_at=item.outline_approved_at, approved_at=item.approved_at, slide_count=len(slides), slides=[SlideRead(id=x.id, position=x.position, content=x.content_json, approved_at=x.approved_at) for x in slides], exports={name:base+name for name in files} if item.export_dir else {})

    def mutable(self, item):
        self.content.mutable_package(self.content.get(item.package_id))
        if item.status == "approved": raise ConflictError("Approved carousels are immutable; create a new draft version")

    def dirty(self, item):
        item.outline_approved_at=None
        self.content.invalidate(self.content.get(item.package_id))

    def slide(self, item, slide_id):
        row=self.session.get(ExperienceCarouselSlide, slide_id)
        if row is None or row.carousel_id != item.id: raise NotFoundError("Slide does not belong to this carousel")
        return row

    def validate_resources(self, value):
        asset, template = self.content.resources(VisualConceptUpdate(metaphor=value.headline, headline=value.headline, robot_asset_id=value.robot_asset_id, template_id=value.template_id, robot_composition=value.robot_composition))
        secondary = None
        if value.secondary_robot_asset_id is not None:
            secondary = self.session.get(Asset, value.secondary_robot_asset_id)
            if secondary is None or secondary.type != "robot" or not secondary.approved:
                raise ConflictError("Choose an approved second robot asset before saving the slide")
        return asset, template, secondary

    def motif_context(self, item, value):
        return {
            "source": item.source_snapshot_json,
            "slide_headline": value.headline,
            "slide_body": value.body,
            "slide_annotation": value.annotation,
            "slide_role": value.slide_role,
            "external_annotations": [value.annotation] if value.annotation else [],
        }

    async def generate_motif(self, package_id, carousel_id, slide_id, request: MotifGenerateRequest):
        item = self.get(package_id, carousel_id)
        self.mutable(item)
        row = self.slide(item, slide_id)
        value = SlideContent.model_validate(row.content_json)
        if (
            value.visual_type != "diagram"
            and request.operation != "update_labels"
            and request.kind not in {"auto", "creative_image", "creative_svg"}
        ):
            raise ConflictError("Legacy node motifs require the Diagram visual layout")
        direction = (request.prompt or value.motif_prompt or f"{value.headline}\n{value.body}").strip()
        if not direction:
            raise ConflictError("Enter a motif direction before generating")
        context = self.motif_context(item, value)

        if request.operation == "update_labels":
            previous = value.motif
            if not isinstance(previous, CreativeMotif) or not request.correction or not request.correction.strip():
                raise ConflictError("Choose a generated creative motif and describe the label change first")
            service_class = CreativeMotifService if previous.kind == "creative_svg" else ImageMotifService
            value.motif = await service_class(self.session, self.content.registry, self.config).update_labels(
                direction, request.correction, previous_id=previous.generation_id, lesson_context=context,
            )
        elif request.kind in {"auto", "creative_image", "creative_svg"}:
            previous_id = value.motif.generation_id if isinstance(value.motif, CreativeMotif) else None
            service_class = CreativeMotifService if request.kind == "creative_svg" else ImageMotifService
            value.motif = await service_class(self.session, self.content.registry, self.config).generate(
                direction, correction=request.correction, previous_id=previous_id, lesson_context=context,
            )
        else:
            generated = await AIService(self.session, self.content.registry).generate_structured(
                task_type="visual_director", output_model=VisualMotif,
                prompt=self.content.prompt(
                    "Create a still visual motif for this carousel slide. Return 2–8 named nodes, valid edges, short labels, and the requested kind. Preserve source claims and keep the visual legible at slide size.",
                    {"source": context["source"], "slide": value.model_dump(mode="json"), "direction": direction, "requested_kind": request.kind},
                ),
            )
            if request.kind != "auto" and generated.kind != request.kind:
                raise ConflictError("Generated motif has a different format; retry or use Auto")
            value.motif = normalize_motif(generated)

        value.motif_prompt = direction
        row.content_json = value.model_dump(mode="json")
        row.approved_at = None
        self.dirty(item)
        self.session.commit()
        return self.read(item)

    def motif_generation(self, package_id, carousel_id, slide_id, generation_id):
        item = self.get(package_id, carousel_id)
        row = self.slide(item, slide_id)
        value = SlideContent.model_validate(row.content_json)
        current = value.motif.generation_id if isinstance(value.motif, CreativeMotif) else None
        creative = CreativeMotifService(self.session, self.content.registry, self.config)
        while current:
            record = creative.archive(current)
            if current == generation_id:
                source_name = record.get("selected_source")
                if source_name:
                    record["generated_source"] = (self.config.data_path / "motif_generations" / current / source_name).read_text()
                return record
            current = record.get("previous_generation_id")
        raise NotFoundError("Motif generation is not linked to this slide")

    def motif_generation_image(self, package_id, carousel_id, slide_id, generation_id):
        self.motif_generation(package_id, carousel_id, slide_id, generation_id)
        return CreativeMotifService(self.session, self.content.registry, self.config).image_path(generation_id)

    async def generate(self, package_id, request):
        package=self.content.get(package_id); self.content.mutable_package(package)
        if package.format != "carousel": raise ConflictError("Select a carousel package")
        count=request.slide_count or (5 if request.carousel_type == "technical_breakdown" else 6)
        context=self.content.context(package.experience_id)
        context.update(outline=package.outline, carousel_type=request.carousel_type, slide_count=count)
        outline=await AIService(self.session, self.content.registry).generate_structured(task_type="experience_carousel_planner", output_model=CarouselOutline, prompt=self.content.prompt(f"Plan a coherent {request.carousel_type} LinkedIn carousel with {count} slides. Begin with a hook, finish with a takeaway. Story covers context, event, discovery, change, lesson; comparison covers approaches and supported outcomes; technical_breakdown covers context, diagnosis, implementation and reusable rule. Return title, carousel_type and ordered slide objects. Respect headline/body/annotation limits; use short copy for diagram/process slides. Suggest varied visual types and robot tags. Never invent filler or failure for a successful experiment. If source details are missing, keep copy qualified and request clarification.", context))
        if len(outline.slides)!=count or outline.carousel_type!=request.carousel_type: raise ConflictError("AI outline did not match the selected structure/count; retry or choose fewer slides")
        assets=list(self.session.scalars(select(Asset).where(Asset.type=="robot", Asset.approved.is_(True)).order_by(Asset.id)).all())
        templates=list(self.session.scalars(select(PosterTemplate).where(PosterTemplate.active.is_(True)).order_by(PosterTemplate.id)).all())
        if not assets or not templates: raise ConflictError("Approve a robot asset and seed a template first")
        item=ExperienceCarousel(package_id=package_id, version=self.content.next_version(ExperienceCarousel, package_id), title=outline.title, carousel_type=outline.carousel_type, status="draft", source_snapshot_json=context)
        self.session.add(item); self.session.flush()
        chooser=VisualService(self.session, self.content.registry, self.config)
        for index, suggestion in enumerate(outline.slides):
            tags=suggestion.desired_pose_tags
            asset=chooser._choose_asset(assets, tags) if tags else assets[index%len(assets)]
            value=SlideContent(**suggestion.model_dump(), robot_asset_id=asset.id, template_id=templates[index%len(templates)].id)
            self.session.add(ExperienceCarouselSlide(carousel_id=item.id, position=index+1, content_json=value.model_dump(mode="json")))
        package.current_visual_version_id=item.id; self.content.invalidate(package); self.session.commit()
        return self.read(item)

    def clone(self, package_id, carousel_id):
        source=self.get(package_id, carousel_id); package=self.content.get(package_id); self.content.mutable_package(package)
        item=ExperienceCarousel(package_id=package_id, version=self.content.next_version(ExperienceCarousel, package_id), title=source.title, carousel_type=source.carousel_type, status="draft", source_snapshot_json=source.source_snapshot_json)
        self.session.add(item); self.session.flush()
        for row in self.slides(source): self.session.add(ExperienceCarouselSlide(carousel_id=item.id, position=row.position, content_json=dict(row.content_json)))
        package.current_visual_version_id=item.id; self.content.invalidate(package); self.session.commit()
        return self.read(item)

    def edit(self, package_id, carousel_id, slide_id, value):
        item=self.get(package_id, carousel_id); self.mutable(item); row=self.slide(item, slide_id)
        self.validate_resources(value)
        data=value.model_dump(mode="json")
        if row.content_json == data: return self.read(item)
        row.content_json=data; row.approved_at=None
        self.dirty(item); self.session.commit(); return self.read(item)

    async def regenerate(self, package_id, carousel_id, slide_id):
        item=self.get(package_id, carousel_id); self.mutable(item); row=self.slide(item, slide_id)
        context={"source":item.source_snapshot_json,"slides":[x.content_json for x in self.slides(item)],"selected_slide":row.content_json}
        copy=await AIService(self.session, self.content.registry).generate_structured(task_type="experience_carousel_planner", output_model=SlideCopy, prompt=self.content.prompt("Regenerate only this selected slide's headline, body and annotation. Keep its narrative role and the whole carousel context. Do not generate other slides.", context))
        value=SlideContent.model_validate({**row.content_json, **copy.model_dump()})
        return self.edit(package_id, carousel_id, slide_id, value)

    def reorder(self, item, ids):
        rows=self.slides(item)
        if len(ids)!=len(rows) or set(ids)!={x.id for x in rows}: raise ConflictError("Provide each slide exactly once")
        by_id={x.id:x for x in rows}
        for row in rows: row.position=-row.position; row.approved_at=None
        self.session.flush()
        for position, key in enumerate(ids,1): by_id[key].position=position
        self.dirty(item); self.session.commit()

    def order(self, package_id, carousel_id, ids):
        item=self.get(package_id,carousel_id); self.mutable(item); self.reorder(item,ids); return self.read(item)

    def add(self, package_id, carousel_id, value):
        item=self.get(package_id,carousel_id); self.mutable(item); rows=self.slides(item)
        if len(rows)>=8: raise ConflictError("A carousel supports at most eight slides")
        self.validate_resources(value)
        # Insert before the final takeaway; positions are resequenced transactionally.
        row=ExperienceCarouselSlide(carousel_id=item.id, position=len(rows)+1, content_json=value.model_dump(mode="json"))
        self.session.add(row); self.session.flush()
        self.reorder(item,[x.id for x in rows[:-1]]+[row.id,rows[-1].id]); return self.read(item)

    def remove(self, package_id, carousel_id, slide_id):
        item=self.get(package_id,carousel_id); self.mutable(item); rows=self.slides(item)
        if len(rows)<=4: raise ConflictError("A carousel needs at least four slides")
        row=self.slide(item,slide_id); self.session.delete(row); self.session.flush()
        self.reorder(item,[x.id for x in rows if x.id!=slide_id]); return self.read(item)

    def approve_outline(self, package_id, carousel_id):
        item=self.get(package_id,carousel_id); self.mutable(item)
        try:
            CarouselOutline(title=item.title,carousel_type=item.carousel_type,slides=[{k:v for k,v in x.content_json.items() if k in SlideSuggestion.model_fields} for x in self.slides(item)])
        except ValueError as error: raise ConflictError("Outline requires 4–8 slides, a first hook and a final takeaway") from error
        item.outline_approved_at=utc_now(); self.session.commit(); return self.read(item)

    def approve_slide(self, package_id, carousel_id, slide_id):
        item=self.get(package_id,carousel_id); self.mutable(item); row=self.slide(item,slide_id)
        self.validate_resources(SlideContent.model_validate(row.content_json))
        # Approval checks the composed output, including text-fit validation.
        with tempfile.TemporaryDirectory() as directory:
            self.render_slide(item,row,Path(directory)/"approval-preview.png")
        row.approved_at=utc_now(); self.session.commit(); return self.read(item)

    def approve(self, package_id, carousel_id):
        item=self.get(package_id,carousel_id); self.mutable(item)
        if self.content.get(package_id).current_visual_version_id!=item.id: raise ConflictError("Approve the current carousel version")
        if not item.outline_approved_at or any(not x.approved_at for x in self.slides(item)): raise ConflictError("Approve the outline and every slide composition first")
        item.status="approved"; item.approved_at=utc_now(); self.session.commit(); return self.read(item)

    def render_slide(self, item, row, path):
        value=SlideContent.model_validate(row.content_json); asset,template,secondary_asset=self.validate_resources(value)
        try:
            return PosterService(self.config).render_carousel_slide(content=value,asset=asset,secondary_asset=secondary_asset,template=template,position=row.position,count=len(self.slides(item)),output_path=path)
        except (OSError,ValueError) as error: raise ConflictError(f"Slide {row.position} could not render: {error}") from error

    def preview(self, package_id, carousel_id, slide_id):
        item=self.get(package_id,carousel_id); row=self.slide(item,slide_id)
        with tempfile.TemporaryDirectory() as directory: return self.render_slide(item,row,Path(directory)/"preview.png").read_bytes()

    def render_all(self, package_id, carousel_id):
        item=self.get(package_id,carousel_id)
        with tempfile.TemporaryDirectory() as directory:
            for row in self.slides(item): self.render_slide(item,row,Path(directory)/f"slide-{row.position:02d}.png")
        return self.read(item)

    def export(self, package_id, carousel_id):
        item=self.get(package_id,carousel_id); package=self.content.get(package_id)
        if item.status!="approved": raise ConflictError("Approve the carousel before export")
        if item.export_dir:
            for filename in self.read(item).exports: self.download(package_id,carousel_id,filename)
            return self.read(item)
        if not package.current_caption_version_id: raise ConflictError("Approve a caption first")
        caption=self.content.version(ExperienceCaptionVersion,package_id,package.current_caption_version_id)
        if caption.status!="approved": raise ConflictError("Approve the current caption before export")
        root=self.config.export_path/"experiences"/f"package-{package_id}"
        destination=root/f"carousel-v{item.version}"
        try:
            root.mkdir(parents=True,exist_ok=True)
            if destination.exists(): raise ConflictError("An export directory already exists; it will not be overwritten")
            with tempfile.TemporaryDirectory(dir=root) as temporary:
                folder=Path(temporary); paths=[]
                for row in self.slides(item): paths.append(self.render_slide(item,row,folder/f"slide-{row.position:02d}.png"))
                images=[]
                try:
                    for path in paths:
                        with Image.open(path) as source: images.append(source.convert("RGB"))
                    images[0].save(folder/"carousel.pdf", "PDF", save_all=True, append_images=images[1:], resolution=144, quality=100, subsampling=0)
                finally:
                    for image in images: image.close()
                with zipfile.ZipFile(folder/"slides.zip","w",compression=zipfile.ZIP_DEFLATED) as archive:
                    for path in paths:
                        info=zipfile.ZipInfo(path.name,date_time=(1980,1,1,0,0,0)); info.compress_type=zipfile.ZIP_DEFLATED
                        archive.writestr(info,path.read_bytes())
                (folder/"caption.txt").write_text(caption.content_json["body"],encoding="utf-8")
                folder.rename(destination)
        except OSError as error: raise ConflictError("Carousel export failed; check the export directory and retry") from error
        item.export_dir=str(destination); item.export_caption_id=caption.id; self.session.commit()
        return self.read(item)

    def download(self, package_id, carousel_id, filename):
        item=self.get(package_id,carousel_id)
        if filename not in self.read(item).exports: raise NotFoundError("Export file does not exist")
        path=(Path(item.export_dir)/filename).resolve()
        if not path.is_relative_to(self.config.export_path.resolve()) or not path.is_file(): raise NotFoundError("Export file is unavailable")
        return path

    def approve_package(self, package):
        if not package.current_visual_version_id or not package.current_caption_version_id: raise ConflictError("Approve a caption and carousel and export first")
        item=self.get(package.id,package.current_visual_version_id)
        caption=self.content.version(ExperienceCaptionVersion,package.id,package.current_caption_version_id)
        if item.status!="approved" or caption.status!="approved" or item.export_caption_id!=caption.id or not item.export_dir: raise ConflictError("Current caption and carousel require approval and matching exports; create a new carousel draft when changing the exported caption")
        self.download(package.id,item.id,"carousel.pdf")
        package.status="approved"; package.approved_at=utc_now(); self.session.commit()
        return self.content.read(package)
