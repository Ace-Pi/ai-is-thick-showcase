import json
from typing import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.ai.registry import ProviderRegistry
from app.errors import AIExecutionError, ConflictError, NotFoundError
from app.models.content import (
    ContentAngleSet,
    ContentBriefVersion,
    ContentPackage,
    PlatformDraftVersion,
    Publication,
)
from app.models.content_planner import ContentScheduleEntry
from app.models.lesson import Lesson
from app.models.series import SeriesItem
from app.models.base import utc_now
from app.models.visual import VisualConcept
from app.schemas.ai import (
    AngleSet,
    AngleSuggestion,
    ContentBriefSuggestion,
    PlatformDraftSuggestion,
)
from app.schemas.content import (
    AngleSelectionUpdate,
    AngleSetRead,
    ContentBriefUpdate,
    ContentBriefVersionRead,
    ContentPackageCreate,
    ContentPackageRead,
    ContentPackageSummary,
    ContentSeriesItemRead,
    ContentVersionStatus,
    DraftGenerationRequest,
    PlatformDraftUpdate,
    PlatformDraftVersionRead,
    PublicationCreate,
    PublicationRead,
    VisualSelectionUpdate,
)
from app.services.ai_service import AIService
from app.schemas.visual import PosterExportRead, VisualConceptRead
from app.services.settings_service import SettingsService


class ContentService:
    def __init__(
        self, session: Session, registry: ProviderRegistry, config: object
    ) -> None:
        self.session = session
        self.registry = registry
        self.config = config

    def list(
        self, *, status: str | None = None, series_id: int | None = None, platform: str | None = None
    ) -> list[ContentPackageSummary]:
        statement = (
            select(ContentPackage)
            .options(
                selectinload(ContentPackage.lesson),
                selectinload(ContentPackage.series_item).selectinload(
                    SeriesItem.series
                ),
                selectinload(ContentPackage.publications),
            )
        )
        if status is not None:
            statement = statement.where(ContentPackage.status == status)
        if series_id is not None:
            statement = statement.join(ContentPackage.series_item).where(SeriesItem.series_id == series_id)
        if platform is not None:
            statement = statement.join(ContentPackage.publications).where(Publication.platform == platform)
        packages = self.session.scalars(
            statement.order_by(ContentPackage.updated_at.desc(), ContentPackage.id.desc())
        ).unique().all()
        return [self._summary(package) for package in packages]

    def create(self, value: ContentPackageCreate) -> ContentPackageRead:
        series_item = self.session.scalar(
            select(SeriesItem)
            .where(SeriesItem.id == value.series_item_id)
            .options(
                selectinload(SeriesItem.lesson), selectinload(SeriesItem.series)
            )
        )
        if series_item is None:
            raise NotFoundError(f"Series item {value.series_item_id} does not exist")

        existing = self.session.scalar(
            select(ContentPackage).where(
                ContentPackage.series_item_id == series_item.id
            )
        )
        if existing is not None:
            return self.get(existing.id)

        package = ContentPackage(
            lesson_id=series_item.lesson_id,
            series_item_id=series_item.id,
            status="drafting",
        )
        series_item.status = "drafting" if series_item.status == "planned" else series_item.status
        self.session.add(package)
        self.session.commit()
        return self.get(package.id)

    def get(self, package_id: int) -> ContentPackageRead:
        return self._read(self._get(package_id))

    async def generate_angles(self, package_id: int) -> ContentPackageRead:
        package = self._get(package_id)
        result = await AIService(self.session, self.registry).generate_structured(
            task_type="content_strategist",
            prompt=self._angles_prompt(package),
            output_model=AngleSet,
        )
        if len(result.angles) != 3:
            raise AIExecutionError("The content strategist must return exactly three angles.")
        version = self._next_version(package.angle_sets)
        package.angle_sets.append(
            ContentAngleSet(
                version=version,
                angles=[angle.model_dump(mode="json") for angle in result.angles],
                status="draft",
            )
        )
        self._mark_drafting(package)
        self.session.commit()
        return self.get(package_id)

    def select_angle(
        self, package_id: int, angle_set_id: int, value: AngleSelectionUpdate
    ) -> ContentPackageRead:
        package = self._get(package_id)
        angle_set = self._angle_set(package, angle_set_id)
        self._require_draft(angle_set.status, "angle set")
        angle = (
            value.edited_angle
            if value.edited_angle is not None
            else AngleSuggestion.model_validate(angle_set.angles[value.selected_index])
        )
        angles = list(angle_set.angles)
        angles[value.selected_index] = angle.model_dump(mode="json")
        angle_set.angles = angles
        angle_set.selected_index = value.selected_index
        angle_set.selected_angle = angle.model_dump(mode="json")
        self.session.commit()
        return self.get(package_id)

    def approve_angle(self, package_id: int, angle_set_id: int) -> ContentPackageRead:
        package = self._get(package_id)
        angle_set = self._angle_set(package, angle_set_id)
        if angle_set.status == "approved":
            return self.get(package_id)
        if angle_set.selected_index is None or angle_set.selected_angle is None:
            raise ConflictError("Select and save one angle before approving it")
        angle_set.status = "approved"
        angle_set.approved_at = utc_now()
        self._mark_drafting(package)
        self.session.commit()
        return self.get(package_id)

    async def generate_brief(self, package_id: int) -> ContentPackageRead:
        package = self._get(package_id)
        angle_set = self._latest_approved_angle(package)
        if angle_set is None or angle_set.selected_angle is None:
            raise ConflictError("Approve a selected angle before generating a brief")
        result = await AIService(self.session, self.registry).generate_structured(
            task_type="content_strategist",
            prompt=self._brief_prompt(package, angle_set),
            output_model=ContentBriefSuggestion,
        )
        package.brief_versions.append(
            ContentBriefVersion(
                angle_set_id=angle_set.id,
                version=self._next_version(package.brief_versions),
                content_json=result.model_dump(mode="json"),
                status="draft",
            )
        )
        self._mark_drafting(package)
        self.session.commit()
        return self.get(package_id)

    def update_brief(
        self, package_id: int, brief_id: int, value: ContentBriefUpdate
    ) -> ContentPackageRead:
        package = self._get(package_id)
        brief = self._brief(package, brief_id)
        self._require_draft(brief.status, "brief")
        brief.content_json = value.model_dump(mode="json")
        self.session.commit()
        return self.get(package_id)

    def approve_brief(self, package_id: int, brief_id: int) -> ContentPackageRead:
        package = self._get(package_id)
        brief = self._brief(package, brief_id)
        if brief.status == "approved":
            return self.get(package_id)
        brief.status = "approved"
        brief.approved_at = utc_now()
        self._mark_drafting(package)
        self.session.commit()
        return self.get(package_id)

    async def generate_drafts(
        self, package_id: int, value: DraftGenerationRequest
    ) -> ContentPackageRead:
        package = self._get(package_id)
        brief = self._latest_approved_brief(package)
        if brief is None:
            raise ConflictError("Approve a brief before generating platform drafts")

        outputs: list[tuple[str, PlatformDraftSuggestion]] = []
        for platform in value.platforms:
            result = await AIService(
                self.session, self.registry
            ).generate_structured(
                task_type="writer",
                prompt=self._draft_prompt(package, brief, platform),
                output_model=PlatformDraftSuggestion,
            )
            if result.platform != platform:
                raise AIExecutionError(
                    f"The writer returned a {result.platform} draft for {platform}."
                )
            outputs.append((platform, result))

        for platform, result in outputs:
            package.draft_versions.append(
                PlatformDraftVersion(
                    platform=platform,
                    version=self._next_platform_version(package, platform),
                    content_json=result.model_dump(mode="json"),
                    status="draft",
                )
            )
        self._mark_drafting(package)
        self.session.commit()
        return self.get(package_id)

    def update_draft(
        self, package_id: int, draft_id: int, value: PlatformDraftUpdate
    ) -> ContentPackageRead:
        package = self._get(package_id)
        draft = self._draft(package, draft_id)
        self._require_draft(draft.status, "platform draft")
        draft.content_json = {
            "platform": draft.platform,
            **value.model_dump(mode="json"),
        }
        self.session.commit()
        return self.get(package_id)

    def approve_draft(self, package_id: int, draft_id: int) -> ContentPackageRead:
        package = self._get(package_id)
        draft = self._draft(package, draft_id)
        if draft.status == "approved":
            return self.get(package_id)
        draft.status = "approved"
        draft.approved_at = utc_now()
        self._refresh_package_status(package)
        self.session.commit()
        return self.get(package_id)

    def _get(self, package_id: int) -> ContentPackage:
        package = self.session.scalar(
            select(ContentPackage)
            .where(ContentPackage.id == package_id)
            .options(
                selectinload(ContentPackage.lesson).selectinload(Lesson.evidence),
                selectinload(ContentPackage.series_item).selectinload(
                    SeriesItem.series
                ),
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
                selectinload(ContentPackage.publications),
            )
        )
        if package is None:
            raise NotFoundError(f"Content package {package_id} does not exist")
        return package

    def _summary(self, package: ContentPackage) -> ContentPackageSummary:
        series_item = self._series_item_read(package.series_item)
        return ContentPackageSummary(
            id=package.id,
            status=package.status,
            selected_visual_concept_id=package.selected_visual_concept_id,
            lesson=package.lesson,
            series_item=series_item,
            updated_at=package.updated_at,
            approved_at=package.approved_at,
            published_at=package.published_at,
            publication_platforms=sorted({item.platform for item in package.publications}),
        )

    def _read(self, package: ContentPackage) -> ContentPackageRead:
        summary = self._summary(package)
        return ContentPackageRead(
            **summary.model_dump(),
            angle_sets=[
                AngleSetRead(
                    id=item.id,
                    version=item.version,
                    angles=[AngleSuggestion.model_validate(angle) for angle in item.angles],
                    selected_index=item.selected_index,
                    selected_angle=(
                        AngleSuggestion.model_validate(item.selected_angle)
                        if item.selected_angle is not None
                        else None
                    ),
                    status=item.status,
                    generated_at=item.generated_at,
                    approved_at=item.approved_at,
                )
                for item in sorted(package.angle_sets, key=lambda value: value.version)
            ],
            brief_versions=[
                ContentBriefVersionRead(
                    id=item.id,
                    version=item.version,
                    angle_set_id=item.angle_set_id,
                    content=ContentBriefSuggestion.model_validate(item.content_json),
                    status=item.status,
                    created_at=item.created_at,
                    approved_at=item.approved_at,
                )
                for item in sorted(
                    package.brief_versions, key=lambda value: value.version
                )
            ],
            visual_concepts=[
                VisualConceptRead.model_validate(item)
                for item in sorted(
                    package.visual_concepts, key=lambda value: value.version
                )
            ],
            poster_exports=[
                PosterExportRead(
                    id=item.id,
                    package_id=item.package_id,
                    visual_concept_id=item.visual_concept_id,
                    size=item.size,
                    width=item.width,
                    height=item.height,
                    file_path=item.file_path,
                    download_url=f"/api/v1/content/packages/{item.package_id}/poster/exports/{item.id}/download",
                    created_at=item.created_at,
                )
                for item in sorted(
                    package.poster_exports, key=lambda value: (value.created_at, value.id)
                )
            ],
            publications=[
                PublicationRead(
                    id=item.id,
                    platform=item.platform,
                    url=item.url,
                    published_at=item.published_at,
                )
                for item in sorted(package.publications, key=lambda value: (value.platform, value.id))
            ],
            draft_versions=[
                PlatformDraftVersionRead(
                    id=item.id,
                    platform=item.platform,
                    version=item.version,
                    content=PlatformDraftSuggestion.model_validate(item.content_json),
                    status=item.status,
                    created_at=item.created_at,
                    approved_at=item.approved_at,
                )
                for item in sorted(
                    package.draft_versions,
                    key=lambda value: (value.platform, value.version),
                )
            ],
        )

    def _series_item_read(
        self, item: SeriesItem | None
    ) -> ContentSeriesItemRead | None:
        if item is None:
            return None
        return ContentSeriesItemRead(
            id=item.id,
            position=item.position,
            working_title=item.working_title,
            status=item.status,
            series_id=item.series_id,
            series_name=item.series.name,
            season=item.series.season,
        )

    def _angle_set(self, package: ContentPackage, angle_set_id: int) -> ContentAngleSet:
        for item in package.angle_sets:
            if item.id == angle_set_id:
                return item
        raise NotFoundError(
            f"Angle set {angle_set_id} does not exist in Content package {package.id}"
        )

    def _brief(self, package: ContentPackage, brief_id: int) -> ContentBriefVersion:
        for item in package.brief_versions:
            if item.id == brief_id:
                return item
        raise NotFoundError(
            f"Brief version {brief_id} does not exist in Content package {package.id}"
        )

    def _draft(self, package: ContentPackage, draft_id: int) -> PlatformDraftVersion:
        for item in package.draft_versions:
            if item.id == draft_id:
                return item
        raise NotFoundError(
            f"Platform draft {draft_id} does not exist in Content package {package.id}"
        )

    def _latest_approved_angle(
        self, package: ContentPackage
    ) -> ContentAngleSet | None:
        approved = [item for item in package.angle_sets if item.status == "approved"]
        return max(approved, key=lambda value: value.version, default=None)

    def _latest_approved_brief(
        self, package: ContentPackage
    ) -> ContentBriefVersion | None:
        approved = [item for item in package.brief_versions if item.status == "approved"]
        return max(approved, key=lambda value: value.version, default=None)

    def _next_version(self, versions: Sequence[object]) -> int:
        return max((getattr(item, "version") for item in versions), default=0) + 1

    def _next_platform_version(self, package: ContentPackage, platform: str) -> int:
        return self._next_version(
            [item for item in package.draft_versions if item.platform == platform]
        )

    def _require_draft(self, status: str, label: str) -> None:
        if status != "draft":
            raise ConflictError(f"Approved {label}s are immutable; generate a new version")

    def _mark_drafting(self, package: ContentPackage) -> None:
        package.status = "drafting"
        package.approved_at = None
        if package.series_item is not None and package.series_item.status != "published":
            package.series_item.status = "drafting"

    def _refresh_package_status(self, package: ContentPackage) -> None:
        latest_brief = max(package.brief_versions, key=lambda value: value.version, default=None)
        latest_by_platform = {
            platform: max(
                [item for item in package.draft_versions if item.platform == platform],
                key=lambda value: value.version,
                default=None,
            )
            for platform in ("linkedin", "x")
        }
        copy_ready = (
            latest_brief is not None
            and latest_brief.status == "approved"
            and all(item is not None and item.status == "approved" for item in latest_by_platform.values())
        )
        # Copy approval is necessary but M6 requires the human to separately
        # approve the complete package and explicitly mark it Ready.
        package.status = "drafting"
        if package.series_item is not None and package.series_item.status != "published":
            package.series_item.status = "drafting"

    def approve_package(self, package_id: int) -> ContentPackageRead:
        package = self._get(package_id)
        self._require_final_components(package)
        if package.status == "published":
            raise ConflictError("Published packages are immutable; create a new package version to revise one")
        package.status = "approved"
        package.approved_at = package.approved_at or utc_now()
        if package.series_item is not None:
            package.series_item.status = "approved"
        self.session.commit()
        return self.get(package_id)

    def select_final_visual(
        self, package_id: int, value: VisualSelectionUpdate
    ) -> ContentPackageRead:
        package = self._get(package_id)
        if package.status != "drafting":
            raise ConflictError("Final visual selection is locked after package approval")
        visual = next(
            (item for item in package.visual_concepts if item.id == value.visual_concept_id),
            None,
        )
        if visual is None:
            raise NotFoundError(
                f"Visual concept {value.visual_concept_id} does not exist in Content package {package.id}"
            )
        if visual.status != "approved":
            raise ConflictError("Only an approved visual can be selected for the final package")
        package.selected_visual_concept_id = visual.id
        self.session.commit()
        return self.get(package_id)

    def mark_ready(self, package_id: int) -> ContentPackageRead:
        package = self._get(package_id)
        if package.status != "approved":
            raise ConflictError("Approve the complete package before marking it Ready")
        package.status = "ready"
        if package.series_item is not None:
            package.series_item.status = "ready"
        self.session.commit()
        return self.get(package_id)

    def record_publication(self, package_id: int, value: PublicationCreate) -> ContentPackageRead:
        package = self._get(package_id)
        if package.status not in {"ready", "published"}:
            raise ConflictError("Mark the approved package Ready before recording publication URLs")
        existing = next((item for item in package.publications if item.platform == value.platform), None)
        if existing is None:
            package.publications.append(Publication(platform=value.platform, url=str(value.url)))
        else:
            existing.url = str(value.url)
            existing.published_at = utc_now()
        self.session.commit()
        return self.get(package_id)

    def mark_published(self, package_id: int) -> ContentPackageRead:
        package = self._get(package_id)
        if package.status != "ready":
            raise ConflictError("Only Ready packages can be marked Published")
        if not package.publications:
            raise ConflictError("Record at least one manual publication URL before marking the package Published")
        package.status = "published"
        package.published_at = utc_now()
        if package.series_item is not None:
            package.series_item.status = "published"
        for entry in self.session.scalars(
            select(ContentScheduleEntry).where(
                ContentScheduleEntry.content_package_id == package.id,
                ContentScheduleEntry.status == "planned",
            )
        ).all():
            entry.status = "published"
            entry.updated_at = package.published_at
        self.session.commit()
        return self.get(package_id)

    def _require_final_components(self, package: ContentPackage) -> None:
        latest_brief = max(package.brief_versions, key=lambda value: value.version, default=None)
        selected_visual = next(
            (item for item in package.visual_concepts if item.id == package.selected_visual_concept_id),
            None,
        )
        latest_drafts = {
            platform: max(
                (item for item in package.draft_versions if item.platform == platform),
                key=lambda value: value.version,
                default=None,
            )
            for platform in ("linkedin", "x")
        }
        if latest_brief is None or latest_brief.status != "approved":
            raise ConflictError("Approve the latest brief before approving the final package")
        if any(item is None or item.status != "approved" for item in latest_drafts.values()):
            raise ConflictError("Approve the latest LinkedIn and X drafts before approving the final package")
        if selected_visual is None or selected_visual.status != "approved":
            raise ConflictError("Select an approved visual for the final package")
        if not any(item.visual_concept_id == selected_visual.id for item in package.poster_exports):
            raise ConflictError("Export a PNG for the selected visual before approving the final package")

    def _brand_context(self) -> str:
        brand = SettingsService(self.session, self.config).get_all().brand
        if brand is None:
            return "No brand record is available; stay direct, technically grounded, pro-AI, and avoid invented experience."
        return json.dumps(brand.model_dump(mode="json"), sort_keys=True)

    def _lesson_context(self, package: ContentPackage) -> str:
        lesson = package.lesson
        evidence = [
            {
                "type": item.type,
                "title": item.title,
                "reference": item.reference,
                "description": item.description,
                "commit_sha": item.commit_sha,
                "file_path": item.file_path,
            }
            for item in lesson.evidence
        ]
        return json.dumps(
            {
                "title": lesson.title,
                "summary": lesson.summary,
                "category": lesson.category,
                "project": lesson.project,
                "trying_to_do": lesson.trying_to_do,
                "what_went_wrong": lesson.what_went_wrong,
                "what_tried": lesson.what_tried,
                "what_fixed_it": lesson.what_fixed_it,
                "why_fix_worked": lesson.why_fix_worked,
                "what_learned": lesson.what_learned,
                "where_used": lesson.where_used,
                "tags": lesson.tags,
                "evidence": evidence,
            },
            sort_keys=True,
        )

    def _angles_prompt(self, package: ContentPackage) -> str:
        return f"""Generate exactly three distinct content angles for one engineering lesson.

Use only the supplied lesson and evidence. Do not invent personal experience, outcomes,
measurements, projects, or facts. Keep the series pro-AI: explain the engineering fix,
not just the failure. Return exactly three objects matching the requested schema.

BRAND RULES:
{self._brand_context()}

SERIES CONTEXT:
{package.series_item.working_title if package.series_item else "Standalone content package"}

LESSON AND EVIDENCE:
{self._lesson_context(package)}
"""

    def _brief_prompt(self, package: ContentPackage, angle_set: ContentAngleSet) -> str:
        return f"""Turn the approved angle below into a concise content brief.

Use only the supplied lesson, evidence, and approved angle. Do not add unsupported
personal claims or metrics. Make the fix practical and the rule reusable.

BRAND RULES:
{self._brand_context()}

APPROVED ANGLE:
{json.dumps(angle_set.selected_angle, sort_keys=True)}

LESSON AND EVIDENCE:
{self._lesson_context(package)}
"""

    def _draft_prompt(
        self, package: ContentPackage, brief: ContentBriefVersion, platform: str
    ) -> str:
        platform_rules = (
            "Use a clear professional post with line breaks and a useful closing question."
            if platform == "linkedin"
            else "Write a sharp concise thread-style post; keep it readable within one post and avoid filler."
        )
        return f"""Write the {platform} draft from the approved brief below.

{platform_rules} Use only the supplied brief and lesson evidence. Do not invent personal
experience, project outcomes, metrics, or citations. Return platform={platform}.

BRAND RULES:
{self._brand_context()}

APPROVED BRIEF:
{json.dumps(brief.content_json, sort_keys=True)}

LESSON AND EVIDENCE:
{self._lesson_context(package)}
"""
