import json
import io
import tempfile
import zipfile
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.registry import ProviderRegistry
from app.config import AppConfig
from app.errors import ConflictError, NotFoundError
from app.models.content import ContentPackage
from app.models.visual import Asset, PosterExport, PosterTemplate, VisualConcept
from app.models.series import SeriesItem
from app.models.base import utc_now
from app.schemas.ai import ContentBriefSuggestion, VisualCopyOptions
from app.schemas.content import ContentPackageRead
from app.schemas.visual import (
    AssetRead,
    PosterExportRead,
    PosterSize,
    PosterTemplateRead,
    VisualConceptRead,
    MotifGenerateRequest,
    VisualConceptSuggestion,
    VisualConceptUpdate,
    RobotComposition,
    VisualMotif,
    CreativeMotif,
)
from app.services.ai_service import AIService
from app.services.content_service import ContentService
from app.services.motif_service import default_motif, fallback_motif, normalize_motif
from app.services.poster_service import PosterService
from app.services.creative_motif_service import CreativeMotifService
from app.services.image_motif_service import ImageMotifService


def infer_motif_kind(prompt: str) -> str:
    """Choose a visual grammar deterministically when Auto has a clear signal."""
    direction = f" {prompt.casefold()} "
    if any(term in direction for term in ("before/after", "before after", "versus", " vs ", "comparison", "compare")) or ("left" in direction and "right" in direction):
        return "before_after"
    if any(term in direction for term in ("verification", "verify", "check and retry", "feedback loop", "iteration loop", "retry loop")):
        return "verification_loop"
    if any(term in direction for term in ("boundary", "inside and outside", "inside/outside", "scope", "contained context", "allowed context")):
        return "context_boundary"
    if any(term in direction for term in ("tool stack", "stack", "layered", "layers", "hierarchy")):
        return "tool_stack"
    return "agent_flow"


class VisualService:
    def __init__(self, session: Session, registry: ProviderRegistry, config: AppConfig) -> None:
        self.session = session
        self.registry = registry
        self.config = config

    def get_package(self, package_id: int) -> ContentPackageRead:
        package = self._get_package(package_id)
        result = ContentService(self.session, self.registry, self.config)._read(package)
        for concept in result.visual_concepts:
            if not isinstance(concept.motif, CreativeMotif):
                concept.motif = normalize_motif(concept.motif or default_motif(concept.metaphor, concept.headline))
            if concept.motif_prompt is None:
                concept.motif_prompt = concept.metaphor
        return result

    async def generate(self, package_id: int) -> ContentPackageRead:
        package = self._get_package(package_id)
        brief = self._latest_approved_brief(package)
        if brief is None:
            raise ConflictError("Approve a brief before generating a visual direction")
        assets = list(
            self.session.scalars(
                select(Asset).where(Asset.type == "robot", Asset.approved.is_(True)).order_by(Asset.id)
            ).all()
        )
        templates = list(
            self.session.scalars(
                select(PosterTemplate).where(PosterTemplate.active.is_(True)).order_by(PosterTemplate.id)
            ).all()
        )
        if not assets or not templates:
            raise ConflictError("Seed or approve at least one robot asset and poster template first")
        result = await AIService(self.session, self.registry).generate_structured(
            task_type="visual_director",
            prompt=self._visual_prompt(package, brief, assets, templates),
            output_model=VisualConceptSuggestion,
        )
        asset = self._choose_asset(assets, result.desired_pose_tags)
        template = self._choose_template(templates, result.template_suggestion)
        annotation_slots = self._annotation_slots(result.annotations, result.annotation)
        concept = VisualConcept(
            package_id=package.id,
            version=self._next_version(package.visual_concepts),
            metaphor=result.metaphor,
            motif_prompt=result.motif_prompt or result.metaphor,
            motif_json=normalize_motif(result.motif or default_motif(result.metaphor, result.headline)).model_dump(mode="json"),
            desired_pose_tags=result.desired_pose_tags,
            robot_asset_id=asset.id,
            template_id=template.id,
            headline=result.headline,
            subheadline=result.subheadline,
            annotation=result.annotation,
            annotations_json=annotation_slots,
            footer=result.footer,
            robot_composition_json=self._validated_composition(result.robot_composition, asset, fallback=True).model_dump(mode="json"),
            status="draft",
        )
        package.visual_concepts.append(concept)
        self.session.commit()
        self.session.expire_all()
        return self.get_package(package_id)

    def duplicate(self, package_id: int, concept_id: int) -> ContentPackageRead:
        """Create an editable version without changing approved poster copy or artwork."""
        package = self._get_package(package_id)
        source = self._concept(package, concept_id)
        concept = VisualConcept(
            package_id=package.id,
            version=self._next_version(package.visual_concepts),
            metaphor=source.metaphor,
            motif_prompt=source.motif_prompt,
            motif_json=source.motif_json,
            desired_pose_tags=list(source.desired_pose_tags or []),
            robot_asset_id=source.robot_asset_id,
            secondary_robot_asset_id=source.secondary_robot_asset_id,
            robot_composition_json=source.robot_composition_json,
            secondary_robot_composition_json=source.secondary_robot_composition_json,
            template_id=source.template_id,
            headline=source.headline,
            subheadline=source.subheadline,
            annotation=source.annotation,
            annotations_json=source.annotations_json,
            annotation_layouts_json=source.annotation_layouts_json,
            footer=source.footer,
            status="draft",
        )
        package.visual_concepts.append(concept)
        self.session.commit()
        self.session.expire_all()
        return self.get_package(package_id)

    def update(
        self, package_id: int, concept_id: int, value: VisualConceptUpdate
    ) -> ContentPackageRead:
        package = self._get_package(package_id)
        concept = self._concept(package, concept_id)
        self._require_draft(concept)
        asset = self._asset(value.robot_asset_id)
        if asset.type != "robot" or not asset.approved:
            raise ConflictError("Choose an approved robot asset before saving the composition")
        template = self._template(value.template_id)
        if not template.active:
            raise ConflictError("Choose an active poster template before saving the composition")
        payload = value.model_dump(mode="json", exclude_unset=True)
        motif = payload.pop("motif", None)
        annotations = payload.pop("annotations", None)
        annotation_layouts = payload.pop("annotation_layouts", None)
        robot_composition = payload.pop("robot_composition", None)
        secondary_asset_id = payload.pop("secondary_robot_asset_id", concept.secondary_robot_asset_id)
        secondary_composition = payload.pop("secondary_robot_composition", None)
        secondary_asset = None
        if secondary_asset_id is not None:
            secondary_asset = self._asset(secondary_asset_id)
            if secondary_asset.type != "robot" or not secondary_asset.approved:
                raise ConflictError("Choose an approved second robot asset before saving the composition")
        for field, field_value in payload.items():
            setattr(concept, field, field_value)
        if "motif" in value.model_fields_set:
            if motif and motif.get("kind") in {"creative_svg", "creative_image"}:
                creative = CreativeMotif.model_validate(motif)
                CreativeMotifService(self.session, self.registry, self.config).image_path(creative.generation_id)
                concept.motif_json = creative.model_dump(mode="json")
            else:
                concept.motif_json = normalize_motif(VisualMotif.model_validate(motif)).model_dump(mode="json") if motif else None
        if "annotations" in value.model_fields_set:
            concept.annotations_json = self._annotation_slots(annotations or [], None)
        if "annotation_layouts" in value.model_fields_set:
            concept.annotation_layouts_json = annotation_layouts or []
        composition = RobotComposition.model_validate(
            robot_composition if "robot_composition" in value.model_fields_set else concept.robot_composition_json or {}
        )
        concept.robot_composition_json = self._validated_composition(composition, asset).model_dump(mode="json")
        if secondary_asset is None:
            if secondary_composition is not None:
                raise ConflictError("Choose a second robot before setting its position")
            concept.secondary_robot_asset_id = None
            concept.secondary_robot_composition_json = None
        else:
            concept.secondary_robot_asset_id = secondary_asset.id
            existing = concept.secondary_robot_composition_json or {
                "mode": "free", "position_x": 72, "position_y": 72, "scale": 0.8,
            }
            second = RobotComposition.model_validate(
                secondary_composition if secondary_composition is not None else existing
            )
            concept.secondary_robot_composition_json = self._validated_composition(second, secondary_asset).model_dump(mode="json")
        self.session.commit()
        self.session.expire_all()
        return self.get_package(package_id)

    async def generate_motif(
        self, package_id: int, concept_id: int, value: MotifGenerateRequest
    ) -> ContentPackageRead:
        package = self._get_package(package_id)
        concept = self._concept(package, concept_id)
        self._require_draft(concept)
        prompt = (value.prompt or concept.motif_prompt or concept.metaphor).strip()
        if not prompt:
            raise ConflictError("Enter a motif prompt before generating the still")
        lesson_context = {"title": package.lesson.title, "summary": package.lesson.summary,
                          "what_learned": package.lesson.what_learned, "what_fixed_it": package.lesson.what_fixed_it,
                          "poster_headline": concept.headline, "external_annotations": concept.annotations_json or []}
        if value.operation == "update_labels":
            previous = concept.motif_json or {}
            previous_id = previous.get("generation_id")
            previous_kind = previous.get("kind")
            if not previous_id or previous_kind not in {"creative_image", "creative_svg"}:
                raise ConflictError("Generate a creative motif before updating its labels")
            if not value.correction or not value.correction.strip():
                raise ConflictError("Describe the label change before updating labels")
            service_class = CreativeMotifService if previous_kind == "creative_svg" else ImageMotifService
            result = await service_class(self.session, self.registry, self.config).update_labels(
                prompt, value.correction, previous_id=previous_id, lesson_context=lesson_context)
            concept.motif_json = result.model_dump(mode="json")
            self.session.commit()
            self.session.expire_all()
            return self.get_package(package_id)
        if value.kind in {"auto", "creative_image", "creative_svg"}:
            previous = concept.motif_json or {}
            service_class = CreativeMotifService if value.kind == "creative_svg" else ImageMotifService
            result = await service_class(self.session, self.registry, self.config).generate(
                prompt, correction=value.correction, previous_id=previous.get("generation_id"),
                lesson_context=lesson_context)
            concept.motif_prompt = prompt
            concept.motif_json = result.model_dump(mode="json")
            self.session.commit()
            self.session.expire_all()
            return self.get_package(package_id)
        requested_kind = value.kind
        result = await AIService(self.session, self.registry).generate_structured(
            task_type="visual_director",
            prompt=self._motif_prompt(package, concept, prompt, requested_kind),
            output_model=VisualMotif,
        )
        if requested_kind != "auto" and result.kind != requested_kind:
            result = await AIService(self.session, self.registry).generate_structured(
                task_type="visual_director",
                prompt=self._motif_prompt(package, concept, prompt, requested_kind, correction=True),
                output_model=VisualMotif,
            )
        if requested_kind != "auto" and result.kind != requested_kind:
            result = fallback_motif(requested_kind, prompt, concept.headline)
        concept.motif_prompt = prompt
        concept.motif_json = normalize_motif(result).model_dump(mode="json")
        self.session.commit()
        self.session.expire_all()
        return self.get_package(package_id)

    def motif_generation(self, package_id: int, concept_id: int, generation_id: str) -> dict:
        concept = self._concept(self._get_package(package_id), concept_id)
        current = (concept.motif_json or {}).get("generation_id")
        creative = CreativeMotifService(self.session, self.registry, self.config)
        while current:
            record = creative.archive(current)
            if current == generation_id:
                source_name = record.get("selected_source")
                if source_name:
                    record["generated_source"] = (self.config.data_path / "motif_generations" / current / source_name).read_text()
                record["image_url"] = f"/api/v1/content/packages/{package_id}/visual/{concept_id}/motif/generations/{current}/image" if record.get("selected_png") else None
                return record
            current = record.get("previous_generation_id")
        raise NotFoundError("Motif generation is not linked to this visual concept")

    def creative_motif_image(self, generation_id: str) -> Path:
        return CreativeMotifService(self.session, self.registry, self.config).image_path(generation_id)

    def motif_generation_zip(self, package_id: int, concept_id: int, generation_id: str) -> bytes:
        self.motif_generation(package_id, concept_id, generation_id)
        archive = self.config.data_path / "motif_generations" / generation_id
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            for file in sorted(archive.iterdir()):
                if file.is_file() and file.suffix in {".json", ".svg", ".png"}:
                    bundle.write(file, file.name)
        return output.getvalue()

    async def generate_copy_options(self, package_id: int, concept_id: int) -> VisualCopyOptions:
        package = self._get_package(package_id)
        concept = self._concept(package, concept_id)
        self._require_draft(concept)
        return await AIService(self.session, self.registry).generate_structured(
            task_type="visual_director",
            prompt=f"""Create exactly three concise poster-copy options for this approved visual direction.
Each option needs a short label, exactly two annotations, and one creative footer/CTA. Annotations must be lesson-specific supporting observations, 2-10 words each, and must not repeat the headline. Footer/CTA may be more creative but must not invent metrics, claims, or experience. Return structured data only.

LESSON: {package.lesson.title}
HEADLINE: {concept.headline}
METAPHOR: {concept.metaphor}
MOTIF: {json.dumps(concept.motif_json or {}, sort_keys=True)}
""",
            output_model=VisualCopyOptions,
        )

    def approve(self, package_id: int, concept_id: int) -> ContentPackageRead:
        package = self._get_package(package_id)
        concept = self._concept(package, concept_id)
        if concept.status == "approved":
            return self.get_package(package_id)
        if not concept.robot_asset.approved or not concept.template.active:
            raise ConflictError("An approved robot asset and active template are required")
        if concept.secondary_robot_asset_id is not None:
            second = concept.secondary_robot_asset
            if second is None or second.type != "robot" or not second.approved:
                raise ConflictError("An approved second robot asset is required")
        concept.status = "approved"
        concept.approved_at = utc_now()
        self.session.commit()
        self.session.expire_all()
        return self.get_package(package_id)

    def preview(self, package_id: int, size: PosterSize, concept_id: int | None = None) -> bytes:
        package = self._get_package(package_id)
        concept = self._concept(package, concept_id) if concept_id is not None else self._latest_concept(package)
        if concept is None:
            raise ConflictError("Create a visual direction before previewing a poster")
        renderer = PosterService(self.config)
        with tempfile.NamedTemporaryFile(suffix=".png") as temporary:
            renderer.render(
                concept=concept,
                template=concept.template,
                asset=concept.robot_asset,
                secondary_asset=concept.secondary_robot_asset,
                size=size,
                output_path=Path(temporary.name),
            )
            return Path(temporary.name).read_bytes()

    def export(
        self, package_id: int, size: PosterSize, concept_id: int | None = None
    ) -> PosterExportRead:
        package = self._get_package(package_id)
        concept = self._concept(package, concept_id) if concept_id is not None else self._latest_concept(package)
        if concept is None:
            raise ConflictError("Create a visual direction before exporting a poster")
        existing = next((item for item in concept.poster_exports if item.size == size), None)
        renderer = PosterService(self.config)
        width, height = renderer.dimensions(size)
        output_path = (
            self.config.export_path
            / "posters"
            / f"package-{package.id}-visual-{concept.version}-{size.replace('x', '-')}.png"
        )
        renderer.render(
            concept=concept,
            template=concept.template,
            asset=concept.robot_asset,
            secondary_asset=concept.secondary_robot_asset,
            size=size,
            output_path=output_path,
        )
        if existing is None:
            existing = PosterExport(
                package_id=package.id,
                visual_concept_id=concept.id,
                size=size,
                width=width,
                height=height,
                file_path=str(output_path),
            )
            self.session.add(existing)
        else:
            existing.file_path = str(output_path)
            existing.width = width
            existing.height = height
        self.session.commit()
        return self._export_read(existing)

    def export_path(self, package_id: int, export_id: int) -> Path:
        export = self.session.scalar(
            select(PosterExport).where(
                PosterExport.id == export_id, PosterExport.package_id == package_id
            )
        )
        if export is None:
            raise NotFoundError(f"Poster export {export_id} does not exist")
        path = Path(export.file_path)
        if not path.is_file():
            raise NotFoundError("The poster export file is no longer available")
        return path

    def _get_package(self, package_id: int) -> ContentPackage:
        package = self.session.scalar(
            select(ContentPackage)
            .where(ContentPackage.id == package_id)
            .options(
                selectinload(ContentPackage.lesson),
                selectinload(ContentPackage.series_item).selectinload(SeriesItem.series),
                selectinload(ContentPackage.angle_sets),
                selectinload(ContentPackage.brief_versions),
                selectinload(ContentPackage.draft_versions),
                selectinload(ContentPackage.visual_concepts)
                .selectinload(VisualConcept.robot_asset),
                selectinload(ContentPackage.visual_concepts)
                .selectinload(VisualConcept.secondary_robot_asset),
                selectinload(ContentPackage.visual_concepts)
                .selectinload(VisualConcept.template),
                selectinload(ContentPackage.visual_concepts)
                .selectinload(VisualConcept.poster_exports),
                selectinload(ContentPackage.poster_exports),
            )
        )
        if package is None:
            raise NotFoundError(f"Content package {package_id} does not exist")
        return package

    def _asset(self, asset_id: int) -> Asset:
        asset = self.session.get(Asset, asset_id)
        if asset is None:
            raise NotFoundError(f"Asset {asset_id} does not exist")
        return asset

    def _template(self, template_id: int) -> PosterTemplate:
        template = self.session.get(PosterTemplate, template_id)
        if template is None:
            raise NotFoundError(f"Poster template {template_id} does not exist")
        return template

    def _concept(self, package: ContentPackage, concept_id: int) -> VisualConcept:
        concept = next((item for item in package.visual_concepts if item.id == concept_id), None)
        if concept is None:
            raise NotFoundError(f"Visual concept {concept_id} does not exist in Content package {package.id}")
        return concept

    def _latest_concept(self, package: ContentPackage) -> VisualConcept | None:
        return max(package.visual_concepts, key=lambda item: item.version, default=None)

    def _latest_approved_brief(self, package: ContentPackage):
        approved = [item for item in package.brief_versions if item.status == "approved"]
        return max(approved, key=lambda item: item.version, default=None)

    def _next_version(self, values: list[VisualConcept]) -> int:
        return max((item.version for item in values), default=0) + 1

    def _require_draft(self, concept: VisualConcept) -> None:
        if concept.status != "draft":
            raise ConflictError("Approved visual concepts are immutable; generate a new version")

    def _annotation_slots(self, annotations: list[str], legacy: str | None) -> list[str]:
        values = [str(value).strip() for value in annotations][:2]
        if not values and legacy and legacy.strip():
            values = [legacy.strip()]
        return values

    def _choose_asset(self, assets: list[Asset], tags: list[str]) -> Asset:
        wanted = {tag.casefold() for tag in tags}

        def score(asset: Asset) -> tuple[int, int]:
            metadata = asset.metadata_json or {}
            roles = {str(value).casefold() for value in metadata.get("interaction_roles", []) if isinstance(value, str)}
            pose = str(metadata.get("pose", "")).casefold()
            return (len(wanted.intersection({tag.casefold() for tag in asset.tags} | roles | {pose})), -asset.id)

        return max(assets, key=score)

    def _validated_composition(self, composition: RobotComposition, asset: Asset, *, fallback: bool = False) -> RobotComposition:
        roles = {
            str(value).casefold()
            for value in (asset.metadata_json or {}).get("interaction_roles", [])
            if isinstance(value, str)
        }
        if composition.mode == "point" and "point" not in roles:
            if fallback:
                return RobotComposition()
            raise ConflictError("This robot asset has no approved pointing pose")
        if composition.flip and (asset.metadata_json or {}).get("allow_flip") is False:
            raise ConflictError("This robot asset does not allow horizontal flipping")
        return composition

    def _choose_template(self, templates: list[PosterTemplate], suggestion: str) -> PosterTemplate:
        wanted = suggestion.casefold().replace(" ", "-")
        return next(
            (template for template in templates if wanted in {template.key.casefold(), template.name.casefold().replace(" ", "-")} or wanted in template.layout_type.casefold()),
            templates[0],
        )

    def _motif_prompt(self, package, concept, prompt: str, requested_kind: str = "auto", correction: bool = False) -> str:
        return f"""Create one still poster motif from this direction.
The motif is rendered by a fixed composition, so return structured data only: one allowed kind, 2-8 labeled nodes, and edges between named nodes. Do not return SVG, JSX, CSS, coordinates, animation, or code. Keep labels short and concrete.
Use the user's direction as the source of the panel headings and node labels. When it describes left and right sides, preserve those described phrases in the matching panels. Do not replace them with generic examples such as "Bounded task" unless the user asked for that wording.

TYPE CONTRACTS:
- agent_flow: a left-to-right sequence with agent/tool/result roles.
- context_boundary: show what is inside a named boundary and what remains outside; use inside/context and outside node roles.
- verification_loop: include a verify node and edges that visibly return to an earlier step.
- tool_stack: use layered tool nodes that feed an outcome.
- before_after: include at least one node with role before and one with role after; use before_label and after_label for the two panel headings. Copy the user's left/right descriptions into the matching panel heading and nodes. Never make this a single linear process.

REQUESTED KIND: {requested_kind}. When this is not auto, return exactly that kind. When auto, choose the kind that best matches the direction; comparisons, left/right, versus, and before/after requests must use before_after.
{("CORRECTION: Your previous response used the wrong kind. Return the requested kind now; do not return agent_flow." if correction else "")}

ALLOWED KINDS: agent_flow, context_boundary, verification_loop, tool_stack, before_after
VISUAL CONCEPT HEADLINE: {concept.headline}
VISUAL CONCEPT METAPHOR: {concept.metaphor}
USER MOTIF DIRECTION: {prompt}
"""


    def _visual_prompt(self, package, brief, assets, templates) -> str:
        asset_metadata = [
            {"key": item.key, "name": item.name, "category": item.category, "tags": item.tags, "metadata": item.metadata_json}
            for item in assets
        ]
        template_metadata = [
            {"key": item.key, "name": item.name, "layout_type": item.layout_type, "description": item.template_config_json.get("description")}
            for item in templates
        ]
        return f"""Suggest one deterministic poster direction for the approved content brief.
Use only the brief and lesson context. Do not invent claims, metrics, or personal experience.
Choose desired pose tags and interaction roles from the available asset metadata and a template suggestion from the available templates. Do not invent a pointing pose when the metadata does not list one.
Suggest a still motif as structured data using an allowed kind and short labeled nodes. The motif will be rendered by a type-specific fixed composition; never return code, coordinates, SVG, or animation. Use agent_flow for a sequential handoff, context_boundary for inside versus outside scope (with inside/context and outside roles), verification_loop only when there is a verify node and return path, tool_stack for layered capabilities, and before_after only when nodes use both before and after roles plus before_label and after_label. A before_after motif is two panels, never one linear chain.
Final text will be composed by the application; keep it concise and legible. Do not use an asset key, asset name, filename, or template key as poster copy; asset metadata must never appear as poster copy. Suggest two short handwritten-style margin notes—one for the upper-left slot and one for the lower-right slot—and an optional campaign footer/CTA related to the approved brief.

APPROVED BRIEF:
{json.dumps(brief.content_json, sort_keys=True)}
AVAILABLE ROBOT ASSETS:
{json.dumps(asset_metadata, sort_keys=True)}
AVAILABLE TEMPLATES:
{json.dumps(template_metadata, sort_keys=True)}
"""

    def _concept_read(self, concept: VisualConcept) -> VisualConceptRead:
        return VisualConceptRead(
            id=concept.id,
            package_id=concept.package_id,
            version=concept.version,
            metaphor=concept.metaphor,
            motif_prompt=concept.motif_prompt,
            motif=(CreativeMotif.model_validate(concept.motif_json) if concept.motif_json.get("kind") in {"creative_svg", "creative_image"} else normalize_motif(VisualMotif.model_validate(concept.motif_json))) if concept.motif_json else default_motif(concept.metaphor, concept.headline),
            desired_pose_tags=concept.desired_pose_tags,
            robot_asset_id=concept.robot_asset_id,
            template_id=concept.template_id,
            headline=concept.headline,
            subheadline=concept.subheadline,
            annotation=concept.annotation,
            annotations=concept.annotations,
            annotation_layouts=concept.annotation_layouts,
            footer=concept.footer,
            robot_composition=RobotComposition.model_validate(concept.robot_composition_json or {}),
            secondary_robot_asset_id=concept.secondary_robot_asset_id,
            secondary_robot_composition=RobotComposition.model_validate(concept.secondary_robot_composition_json) if concept.secondary_robot_composition_json else None,
            status=concept.status,
            created_at=concept.created_at,
            updated_at=concept.updated_at,
            approved_at=concept.approved_at,
            robot_asset=AssetRead.model_validate(concept.robot_asset),
            template=PosterTemplateRead.model_validate(concept.template),
        )

    def _export_read(self, export: PosterExport) -> PosterExportRead:
        return PosterExportRead(
            id=export.id,
            package_id=export.package_id,
            visual_concept_id=export.visual_concept_id,
            size=export.size,
            width=export.width,
            height=export.height,
            file_path=export.file_path,
            download_url=f"/api/v1/content/packages/{export.package_id}/poster/exports/{export.id}/download",
            created_at=export.created_at,
        )
