"""Create and archive bounded SVG artwork rendered by the fixed Remotion still."""

import json
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from time import perf_counter
from typing import Literal
from xml.etree import ElementTree as ET

from PIL import Image
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.orm import Session

from app.ai.registry import ProviderRegistry
from app.config import AppConfig
from app.errors import AIExecutionError, ConflictError
from app.schemas.visual import CreativeMotif
from app.services.ai_profile_service import AIProfileService
from app.services.ai_service import AIService
from app.services.motif_concept_service import DrawableScene, LAYER_RULES, MotifConceptService
from app.services.motif_review_service import MotifReviewService, candidate_rank, repair_kind, review_status


CANVAS = (960, 206)
CONCEPT_REWRITE_LIMIT = 2
ELEMENTS = {"svg", "g", "defs", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan", "linearGradient", "radialGradient", "stop", "clipPath", "mask"}
ATTRIBUTES = {"xmlns", "width", "height", "viewBox", "id", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "d", "points", "fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-dasharray", "stroke-opacity", "fill-opacity", "opacity", "transform", "font-family", "font-size", "font-weight", "text-anchor", "dominant-baseline", "letter-spacing", "offset", "stop-color", "stop-opacity", "gradientUnits", "gradientTransform", "mask", "clip-path"}
REFERENCE = re.compile(r"url\(#[A-Za-z][A-Za-z0-9_-]*\)")


# Shared by the director and both background generators; label copy never enters
# the background brief passed to the image/SVG model.
TEXT_FREE = ("Background artwork must contain no letters, numbers, words, labels, captions, headings, logos, watermarks, "
             "fake UI copy, pseudo-typography or unreadable glyphs. Documents, screens and equipment "
             "must use non-textual geometry and coloured sections. Do not draw text placeholders, label boxes, speech bubbles, "
             "chat bubbles or word balloons. Represent prompts and inputs with neutral unmarked shapes.")


class MotifLabel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,39}$")
    text: str = Field(min_length=1, max_length=48, pattern=r"^\S+(?: \S+)*$")
    role: str = Field(min_length=1, max_length=80)
    # Normalised motif coordinates, never full-poster coordinates.
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    align: Literal["left", "center", "right"] = "center"
    emphasis: bool = False
    placement_guidance: str = Field(min_length=1, max_length=300)


class LabelPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    labels: list[MotifLabel] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def unique_ids(self):
        if len({label.id for label in self.labels}) != len(self.labels):
            raise ValueError("Motif label IDs must be unique")
        return self


class RequiredLabelPlan(LabelPlan):
    labels: list[MotifLabel] = Field(min_length=1, max_length=8)


class SemanticIntent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lesson_meaning: str = Field(min_length=1, max_length=400)
    viewer_takeaway: str = Field(min_length=1, max_length=400)
    essential_objects: list[str] = Field(max_length=12)
    essential_relationships: list[str] = Field(min_length=1, max_length=12)
    explicit_requirements: list[str] = Field(max_length=12)
    text_free_communication: str = Field(min_length=1, max_length=400)
    unmet_requirements: list[str] = Field(default_factory=list, max_length=8, validation_alias=AliasChoices("unmet_requirements", "constraint_conflicts"))


class CreativeBrief(BaseModel):
    model_config = ConfigDict(extra="forbid")
    concept_title: str = Field(min_length=1, max_length=80)
    core_message: str = Field(min_length=1, max_length=500)
    semantic_interpretation: SemanticIntent
    scene: DrawableScene
    visual_metaphor: str = Field(min_length=1, max_length=500)
    focal_object: str = Field(min_length=1, max_length=300)
    supporting_objects: list[str] = Field(default_factory=list, max_length=12)
    composition: str = Field(min_length=1, max_length=1200)
    spatial_relationships: str = Field(min_length=1, max_length=1000)
    visual_hierarchy: str = Field(min_length=1, max_length=800)
    colour_and_lighting: str = Field(min_length=1, max_length=800)
    depth_and_material: str = Field(min_length=1, max_length=800)
    label_strategy: Literal["none", "helpful", "required"] = "none"
    labels: list[MotifLabel] = Field(default_factory=list, max_length=8)
    avoid: list[str] = Field(default_factory=list, max_length=12)
    viewer_interpretation: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def validate_label_plan(self):
        LabelPlan(labels=self.labels)
        if self.label_strategy in {"helpful", "required"} and not self.labels:
            raise ValueError("A helpful or requested label strategy requires at least one Remotion label")
        if self.labels and self.label_strategy == "none":
            self.label_strategy = "helpful"
        return self


class SVGComposition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    svg_source: str = Field(min_length=100, max_length=100_000)




def validate_svg(source: str) -> str:
    """Allow only self-contained SVG geometry and paint, with no executable content."""
    if len(source.encode()) > 100_000:
        raise ValueError("SVG source exceeds the size limit")
    # Models often annotate their SVG with harmless XML comments. Strip these
    # before the declaration check and before passing the source to Chromium.
    source = re.sub(r"<!--.*?-->", "", source, flags=re.DOTALL)
    if "<!" in source or "<?" in source:
        raise ValueError("SVG declarations, entities and oversized sources are forbidden")
    try:
        root = ET.fromstring(source)
    except ET.ParseError as error:
        raise ValueError(f"Generated SVG is not well-formed ({error}); complete all tags and attributes") from error
    if root.tag not in {"svg", "{http://www.w3.org/2000/svg}svg"}:
        raise ValueError("Generated artwork must have an SVG root")
    if root.attrib.get("viewBox") != "0 0 960 206":
        raise ValueError("SVG viewBox must match the 960 × 206 motif canvas")
    if len(list(root.iter())) > 400:
        raise ValueError("SVG has too many elements")
    ids = set()
    references = set()
    for element in root.iter():
        name = element.tag.rsplit("}", 1)[-1]
        if name not in ELEMENTS or (element.tag.startswith("{") and not element.tag.startswith("{http://www.w3.org/2000/svg}")):
            raise ValueError(f"SVG element {name} is not allowed")
        if element.tail and len(element.tail) > 3000 or element.text and len(element.text) > 3000:
            raise ValueError("SVG text is too long")
        for raw_key, value in element.attrib.items():
            key = raw_key.rsplit("}", 1)[-1]
            if key not in ATTRIBUTES or (raw_key.startswith("{") and not raw_key.startswith("{http://www.w3.org/2000/svg}")):
                raise ValueError(f"SVG attribute {key} is not allowed")
            if any(term in value.casefold() for term in ("javascript:", "data:", "http:", "https:", "expression(", "@import", "<", ">", ";")):
                raise ValueError("SVG contains an external or executable reference")
            for match in re.finditer(r"url\([^)]*\)", value):
                if not REFERENCE.fullmatch(match.group()):
                    raise ValueError("Only local SVG paint references are allowed")
                references.add(match.group()[5:-1])
            if key == "id":
                if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", value) or value in ids:
                    raise ValueError("SVG IDs must be unique and simple")
                ids.add(value)
    if not references <= ids:
        raise ValueError("SVG contains an unresolved local reference")
    return source


def validate_background_svg(source: str) -> str:
    source = validate_svg(source)
    if any(element.tag.rsplit("}", 1)[-1] in {"text", "tspan"} or
           (element.text or "").strip() for element in ET.fromstring(source).iter()):
        raise ValueError("SVG background must be text-free; return labels separately")
    return source


def recover_truncated_svg(source: str) -> str | None:
    """Close an otherwise valid SVG prefix without inventing missing geometry."""
    clean = re.sub(r"<!--.*?-->", "", source, flags=re.DOTALL)
    if "<!" in clean or "<?" in clean or clean.rstrip().endswith("</svg>"):
        return None
    end = clean.rfind(">")
    if end < 300:
        return None
    prefix = clean[:end + 1]
    stack: list[str] = []
    tags = list(re.finditer(r"<(/?)([A-Za-z][A-Za-z0-9]*)(?:\s[^<>]*?)?\s*(/?)>", prefix))
    if not tags or tags[0].group(2) != "svg":
        return None
    for tag in tags:
        name = tag.group(2)
        if tag.group(1):
            if not stack or stack[-1] != name:
                return None
            stack.pop()
        elif not tag.group(3):
            stack.append(name)
    if not stack or stack[0] != "svg":
        return None
    recovered = prefix + "".join(f"</{name}>" for name in reversed(stack))
    try:
        validated = validate_svg(recovered)
        if len(list(ET.fromstring(validated).iter())) < 6:
            return None
        return validated
    except ValueError:
        return None


class CreativeMotifService:
    canvas = CANVAS

    def __init__(self, session: Session, registry: ProviderRegistry, config: AppConfig) -> None:
        self.session, self.registry, self.config = session, registry, config

    async def generate(self, prompt: str, *, correction: str | None = None, previous_id: str | None = None, lesson_context: dict | None = None) -> CreativeMotif:
        self._review_context = lesson_context or {}
        generation_started = perf_counter()
        generation_id = uuid.uuid4().hex
        archive = self.config.data_path / "motif_generations" / generation_id
        archive.mkdir(parents=True, exist_ok=False)
        director = AIProfileService(self.session, self.registry).get("creative_motif_director")
        developer = AIProfileService(self.session, self.registry).get("creative_motif_developer")
        concept_reviewer = AIProfileService(self.session, self.registry).get("creative_motif_reviewer")
        reviewer = concept_reviewer if self.config.creative_vision_enabled else None
        record = {"generation_id": generation_id, "prompt": prompt, "correction": correction, "previous_generation_id": previous_id,
                  "request_mode": "revision" if correction and correction.strip() and previous_id else "fresh",
                  "lesson_context": self._review_context, "status": "developing_concept", "canvas": list(CANVAS), "models": {"director": _profile(director), "developer": _profile(developer), "concept_reviewer": _profile(concept_reviewer)},
                  "concept_limits": {"max_checks": CONCEPT_REWRITE_LIMIT + 1, "max_rewrites": CONCEPT_REWRITE_LIMIT}, "attempts": []}
        if reviewer:
            record["models"]["reviewer"] = _profile(reviewer)
        self._write(archive, record)
        try:
            previous = self._read(previous_id) if record["request_mode"] == "revision" else None
            director_started = perf_counter()
            director_ai = AIService(self.session, self.registry)
            brief = await director_ai.generate_structured(
                task_type="creative_motif_director", output_model=CreativeBrief,
                prompt=self._director_prompt(prompt, correction, previous, lesson_context=lesson_context))
            brief = await self._ensure_requested_labels(director_ai, prompt, correction, brief)
            record["semantic_interpretation"] = brief.semantic_interpretation.model_dump()
            record["creative_brief"] = brief.model_dump(mode="json")
            record["director_duration_ms"] = round((perf_counter() - director_started) * 1000)
            self._write(archive, record)
            prepared = await self._prepare_brief(director_ai, prompt, brief, lesson_context, record, archive)
            if prepared is None:
                raise ConflictError(f"No drawable motif concept passed the preflight check. Generation {generation_id} retains the checks; no image was rendered.")
            brief = prepared
            record.update(creative_brief=brief.model_dump(mode="json"), semantic_interpretation=brief.semantic_interpretation.model_dump())
            record["director_usage"] = director_ai.last_usage
            record["status"] = "building_illustration"
            self._write(archive, record)
            feedback = ""
            source = ((self.config.data_path / "motif_generations" / previous_id / previous["selected_source"]).read_text()
                      if previous and correction and previous.get("selected_source") else None)
            technical_repairs = 0
            visual_repairs = 0
            best = None
            for number in range(1, 6):
                attempt = {"number": number, "creative_brief": brief.model_dump(mode="json"), "render_status": "pending", "visual_review": {"status": "unavailable", "reason": "No vision reviewer is configured"}}
                record["attempts"].append(attempt)
                self._write(archive, record)
                try:
                    developer_started = perf_counter()
                    developer_ai = AIService(self.session, self.registry)
                    composition = await developer_ai.generate_structured(
                        task_type="creative_motif_developer", output_model=SVGComposition,
                        prompt=self._developer_prompt(prompt, brief, correction, source, feedback))
                    attempt["developer_duration_ms"] = round((perf_counter() - developer_started) * 1000)
                    attempt["developer_usage"] = developer_ai.last_usage
                    source = composition.svg_source
                    source_name = f"candidate-{number}.svg"
                    (archive / source_name).write_text(source)
                    attempt["source_file"] = source_name
                    source = validate_background_svg(source)
                    (archive / source_name).write_text(source)
                    started = perf_counter()
                    png_name = f"candidate-{number}.png"
                    background_name = f"candidate-{number}-background.png"
                    self._render(source, archive / background_name)
                    background_review = await self._review(archive / background_name, prompt, brief, reviewer, layer="background")
                    attempt["background_review"] = background_review
                    labels = brief.labels
                    label_attempts = []
                    review = background_review
                    if labels:
                        for label_number in range(3):
                            labels_data = [label.model_dump() for label in labels]
                            if labels:
                                try:
                                    self._render(source, archive / png_name, labels=labels_data)
                                    review = await self._review(archive / png_name, prompt, brief, reviewer, layer="labels", labels=labels_data)
                                except ConflictError as error:
                                    if "Motif labels cannot fit" not in str(error):
                                        raise
                                    (archive / png_name).write_bytes((archive / background_name).read_bytes())
                                    review = {"status": "failed", "failure_layer": "labels", "issues": [str(error)],
                                              "corrections": ["Reduce label count or shorten wording so all labels fit without collisions"]}

                            else:
                                (archive / png_name).write_bytes((archive / background_name).read_bytes())
                                review = background_review
                            label_attempts.append({"labels": labels_data, "visual_review": review})
                            if review["status"] != "failed" or repair_kind(review) != "labels" or label_number == 2:
                                break
                            repaired = await director_ai.generate_structured(
                                task_type="creative_motif_director", output_model=LabelPlan,
                                prompt=self._label_repair_prompt(prompt, brief, labels_data, review))
                            labels = repaired.labels
                    else:
                        (archive / png_name).write_bytes((archive / background_name).read_bytes())
                    attempt.update(render_status="passed", png_file=png_name, background_file=background_name,
                                   labels=[label.model_dump() for label in labels], label_attempts=label_attempts,
                                   render_duration_ms=round((perf_counter() - started) * 1000),
                                   technical_review={"passed": True, "dimensions": list(CANVAS)}, visual_review=review)
                    rank = candidate_rank(review)
                    if best is None or rank > best[0]:
                        best = (rank, number, source_name, png_name)
                        record.update(selected_attempt=number, selected_source=source_name, selected_png=png_name,
                                      selected_background=background_name, labels=attempt["labels"],
                                      creative_brief=attempt["creative_brief"], semantic_interpretation=brief.semantic_interpretation.model_dump(),
                                      status=review_status(review), selection_rationale=self._selection_reason(review),
                                      selected_review=review)
                    if review["status"] == "failed" and repair_kind(review) not in {"labels", "reviewer"} and visual_repairs < 2:
                        visual_repairs += 1
                        feedback = "; ".join(review.get("corrections") or review.get("issues") or ["Improve prompt adherence"])
                        attempt["repair"] = {"classification": repair_kind(review), "changes": feedback}
                        if repair_kind(review) == "conceptual":
                            revised = await self._reconsider_brief(director_ai, prompt, lesson_context, review, attempt, record=record, archive=archive)
                            if revised is None:
                                self._write(archive, record)
                                break
                            brief = revised
                            feedback = ""
                            source = None
                        record["status"] = "refining"
                        self._write(archive, record)
                        continue
                    record["status"] = review_status(record["selected_review"])
                    record["generation_duration_ms"] = round((perf_counter() - generation_started) * 1000)
                    self._write(archive, record)
                    return CreativeMotif(title=record["creative_brief"]["concept_title"], generation_id=generation_id, review_status=record["status"])
                except (ValueError, ConflictError) as error:
                    feedback = str(error)[:1000]
                    attempt.setdefault("developer_duration_ms", round((perf_counter() - developer_started) * 1000))
                    attempt.update(render_status="failed", technical_review={"passed": False, "issues": [feedback]})
                    self._write(archive, record)
                    technical_repairs += 1
                    if technical_repairs >= 3:
                        break
            if best:
                record["status"] = "needs_user_review"
                record["generation_duration_ms"] = round((perf_counter() - generation_started) * 1000)
                self._write(archive, record)
                return CreativeMotif(title=record["creative_brief"]["concept_title"], generation_id=generation_id, review_status=record["status"])
            # A model may stop in the middle of an attribute. Keep its original
            # source in the archive and show a validated prefix only as a draft.
            recovered_candidates = []
            for attempt in record["attempts"]:
                name = attempt.get("source_file")
                if name:
                    original = (archive / name).read_text()
                    recovered = recover_truncated_svg(original)
                    if recovered:
                        recovered_candidates.append((len(recovered), attempt, recovered))
            for _, attempt, recovered in sorted(recovered_candidates, key=lambda item: item[0], reverse=True):
                number = attempt["number"]
                source_name = f"candidate-{number}-recovered.svg"
                png_name = f"candidate-{number}-recovered.png"
                (archive / source_name).write_text(recovered)
                try:
                    validate_background_svg(recovered)
                    self._render(recovered, archive / png_name, labels=[label.model_dump() for label in brief.labels])
                except (ValueError, ConflictError) as error:
                    attempt["recovery_error"] = str(error)[:500]
                    self._write(archive, record)
                    continue
                attempt["recovered_source_file"] = source_name
                attempt["recovered_png_file"] = png_name
                record.update(status="needs_user_review", selected_attempt=number, selected_source=source_name,
                              selected_png=png_name, recovery_note="The model stopped before completing this SVG. This validated prefix may omit requested objects; inspect and revise before approval.",
                              generation_duration_ms=round((perf_counter() - generation_started) * 1000))
                self._write(archive, record)
                return CreativeMotif(title=brief.concept_title, generation_id=generation_id, review_status="needs_user_review", recovery_note=record["recovery_note"])
            raise ConflictError(f"Creative motif could not render after three attempts. Generation {generation_id} retains its brief, sources and review results.")
        except Exception as error:
            record.update(status="failed", error=str(error)[:1000], generation_duration_ms=round((perf_counter() - generation_started) * 1000))
            self._write(archive, record)
            raise

    async def update_labels(self, prompt: str, instruction: str, *, previous_id: str,
                            lesson_context: dict | None = None) -> CreativeMotif:
        """Revise only the Remotion label layer while reusing the archived background."""
        if not instruction.strip():
            raise ConflictError("Describe the label change before updating labels")
        self._review_context = lesson_context or {}
        started = perf_counter()
        previous = self._read(previous_id)
        previous_archive = self.config.data_path / "motif_generations" / previous_id
        source_name = previous.get("selected_source")
        if not source_name:
            selected = previous.get("selected_attempt")
            source_name = next((attempt.get("source_file") for attempt in previous.get("attempts", [])
                                if attempt.get("number") == selected and attempt.get("source_file")), None)
        background_name = previous.get("selected_background")
        if not background_name:
            selected = previous.get("selected_attempt")
            background_name = next((attempt.get("background_file") for attempt in previous.get("attempts", [])
                                    if attempt.get("number") == selected and attempt.get("background_file")), None)
        if not source_name or not (previous_archive / source_name).is_file():
            raise ConflictError("The saved motif has no reusable background source; generate a new motif first")
        if not background_name or not (previous_archive / background_name).is_file():
            raise ConflictError("The saved motif has no separate background image to reuse")

        generation_id = uuid.uuid4().hex
        archive = self.config.data_path / "motif_generations" / generation_id
        archive.mkdir(parents=True, exist_ok=False)
        director = AIProfileService(self.session, self.registry).get("creative_motif_director")
        reviewer = AIProfileService(self.session, self.registry).get("creative_motif_reviewer")
        record = {
            "generation_id": generation_id, "kind": previous.get("kind", "creative_svg"),
            "prompt": previous.get("prompt") or prompt, "correction": instruction,
            "previous_generation_id": previous_id, "request_mode": "labels_only",
            "background_source_generation_id": previous_id, "lesson_context": self._review_context,
            "status": "updating_labels", "canvas": list(self.canvas),
            "models": {"director": _profile(director), "reviewer": _profile(reviewer)},
            "attempts": [],
        }
        self._write(archive, record)
        try:
            old_brief = CreativeBrief.model_validate(previous.get("creative_brief", {}))
            ai = AIService(self.session, self.registry)
            if self._explicit_label_removal(instruction):
                plan = LabelPlan(labels=[])
            else:
                plan_model = RequiredLabelPlan if self._explicit_label_request(instruction) else LabelPlan
                plan = await ai.generate_structured(
                    task_type="creative_motif_director", output_model=plan_model,
                    prompt=self._label_update_prompt(record["prompt"], instruction, old_brief,
                                                    [label.model_dump() for label in old_brief.labels]))
            strategy = "none" if not plan.labels else ("required" if self._explicit_label_request(instruction) else "helpful")
            brief_data = old_brief.model_dump(mode="json")
            brief_data.update(label_strategy=strategy, labels=[label.model_dump(mode="json") for label in plan.labels])
            brief = CreativeBrief.model_validate(brief_data)

            source = (previous_archive / source_name).read_text()
            local_source = "candidate-1.svg"
            local_background = "candidate-1-background.png"
            local_png = "candidate-1.png"
            (archive / local_source).write_text(source)
            (archive / local_background).write_bytes((previous_archive / background_name).read_bytes())
            # Always invoke Remotion for this action, including labels=[]; the
            # ComfyUI background is supplied through the unchanged archived SVG.
            self._render(source, archive / local_png,
                         labels=[label.model_dump(mode="json") for label in plan.labels], canvas=self.canvas)
            review_target = f"{record['prompt']}\nRequested label-only change: {instruction}"
            labels = [label.model_dump(mode="json") for label in plan.labels]
            review = await self._review(archive / local_png, review_target, brief, reviewer,
                                        layer="labels", labels=labels)
            attempt = {
                "number": 1, "background_reused": True, "background_source_generation_id": previous_id,
                "background_file": local_background, "source_file": local_source, "png_file": local_png,
                "labels": labels, "label_attempts": [{"labels": labels, "visual_review": review}],
                "visual_review": review,
            }
            record["attempts"].append(attempt)
            record.update(
                status=review_status(review), selected_attempt=1, selected_png=local_png,
                selected_source=local_source, selected_background=local_background, labels=labels,
                creative_brief=brief.model_dump(mode="json"),
                semantic_interpretation=brief.semantic_interpretation.model_dump(mode="json"),
                selected_review=review, selection_rationale=self._selection_reason(review),
                generation_duration_ms=round((perf_counter() - started) * 1000),
            )
            self._write(archive, record)
            return CreativeMotif(kind=record["kind"], title=brief.concept_title,
                                 generation_id=generation_id, review_status=record["status"])
        except Exception as error:
            record.update(status="failed", error=str(error)[:1000],
                          generation_duration_ms=round((perf_counter() - started) * 1000))
            self._write(archive, record)
            raise

    def image_path(self, generation_id: str) -> Path:
        record = self._read(generation_id)
        name = record.get("selected_png")
        if not name:
            raise ConflictError("This generation has no rendered image")
        path = self.config.data_path / "motif_generations" / generation_id / name
        if not path.is_file():
            raise ConflictError("The saved motif PNG is missing")
        return path

    def archive(self, generation_id: str) -> dict:
        return self._read(generation_id)

    def _read(self, generation_id: str | None) -> dict:
        if not generation_id or not re.fullmatch(r"[0-9a-f]{32}", generation_id):
            raise ConflictError("Invalid motif generation ID")
        path = self.config.data_path / "motif_generations" / generation_id / "record.json"
        if not path.is_file():
            raise ConflictError("Motif generation record is missing")
        return json.loads(path.read_text())

    @staticmethod
    def _write(archive: Path, record: dict) -> None:
        temporary = archive / "record.tmp"
        temporary.write_text(json.dumps(record, indent=2, ensure_ascii=False))
        temporary.replace(archive / "record.json")

    def _render(self, source: str, output: Path, *, labels: list[dict] | None = None, canvas: tuple[int, int] = CANVAS) -> None:
        project = self.config.remotion_project_path
        executable = project / "node_modules" / ".bin" / "remotion"
        if not self.config.remotion_enabled or not executable.is_file() or shutil.which("npm") is None:
            raise ConflictError("Remotion is unavailable; install renderer dependencies before generating creative motifs")
        with tempfile.TemporaryDirectory(prefix="ait-creative-") as directory:
            props = Path(directory) / "props.json"
            props.write_text(json.dumps({"svg": source, "labels": labels or [], "canvasWidth": canvas[0], "canvasHeight": canvas[1]}))
            try:
                result = subprocess.run(["npm", "--prefix", str(project), "run", "render:creative", "--", str(output), f"--props={props}"],
                                        capture_output=True, text=True, timeout=60, check=False)
            except (OSError, subprocess.SubprocessError) as error:
                raise ConflictError(f"Remotion render failed: {str(error)[:500]}") from error
            if result.returncode or not output.is_file():
                raise ConflictError(f"Remotion render failed: {(result.stderr or result.stdout)[-800:]}")
        try:
            with Image.open(output) as image:
                if image.size != canvas:
                    raise ConflictError("Remotion rendered the wrong canvas dimensions")
                image.verify()
        except OSError as error:
            raise ConflictError("Remotion produced an invalid PNG") from error

    async def _review(self, png: Path, prompt: str, brief: CreativeBrief, reviewer, *, layer: str = "background", labels: list[dict] | None = None) -> dict:
        return await MotifReviewService(self.config).evaluate(
            png.read_bytes(), prompt, reviewer, context=getattr(self, "_review_context", {}), labels=labels if layer == "labels" else None)

    @staticmethod
    def _check_brief(brief: CreativeBrief) -> None:
        # Creative model reports are advisory. Only application-owned rules can
        # block a layer; an earlier disappointing image is not a new constraint.
        violations = brief.scene.application_violations()
        if violations:
            raise ConflictError("Motif scene includes excluded layer content: " + "; ".join(LAYER_RULES[key] for key in violations))

    @staticmethod
    def _selection_reason(review: dict) -> str:
        return ("Selected by review verification, then semantic clarity, then overall quality. "
                + review.get("decision_reason", review.get("reason", "See per-candidate review evidence.")))[:600]

    async def _prepare_brief(self, ai, prompt, brief, context, record, archive) -> CreativeBrief | None:
        target = prompt + ("\nRequested revision: " + record["correction"] if record.get("correction") else "")
        while True:
            started = perf_counter()
            check = await MotifConceptService(self.session, self.registry).check(
                target, brief.scene, [label.model_dump() for label in brief.labels])
            record.setdefault("concept_checks", []).append({
                "number": len(record.get("concept_checks", [])) + 1, "concept_title": brief.concept_title,
                "scene": brief.scene.model_dump(), "check": check,
                "reported_unmet_requirements": brief.semantic_interpretation.unmet_requirements,
                "duration_ms": round((perf_counter() - started) * 1000)})
            record["preflight_status"] = check["status"]
            self._write(archive, record)
            if check["status"] == "passed":
                return brief
            if check["status"] == "unavailable":
                return None
            revised = await self._rewrite_concept(ai, prompt, context, check, brief, record, archive)
            if revised is None:
                return None
            brief = revised

    async def _rewrite_concept(self, ai, prompt, context, failure, brief, record, archive) -> CreativeBrief | None:
        rewrites = record.setdefault("concept_rewrites", [])
        # Shared across preflight and image repairs, not a fresh budget each time.
        if len(rewrites) >= CONCEPT_REWRITE_LIMIT:
            return None
        change = {"number": len(rewrites) + 1, "from_concept": brief.concept_title,
                  "issues": failure.get("issues", []), "corrections": failure.get("corrections", []), "status": "pending"}
        rewrites.append(change)
        self._write(archive, record)
        try:
            revised = await ai.generate_structured(
                task_type="creative_motif_director", output_model=CreativeBrief,
                prompt=(self._reconcept_prompt(prompt, context, failure) +
                        f"\nCURRENT DRAWABLE SCENE: {brief.scene.model_dump_json()}\n"
                        f"USER REVISION TO PRESERVE: {record.get('correction') or 'none'}\n"
                        "Return concrete depictable objects and visible relationships/effects, not abstract concept names. "
                        "Any previously generated result or changed metaphor is a creative shortcoming to fix, never an application constraint."))
        except AIExecutionError as error:
            change.update(status="failed", reason=str(error)[:400])
            self._write(archive, record)
            return None
        change.update(status="revised", to_concept=revised.concept_title)
        self._write(archive, record)
        return revised

    async def _reconsider_brief(self, ai, prompt: str, context: dict | None, review: dict, attempt: dict, *, record: dict, archive: Path) -> CreativeBrief | None:
        current = CreativeBrief.model_validate(attempt["creative_brief"])
        revised = await self._rewrite_concept(ai, prompt, context, review, current, record, archive)
        prepared = await self._prepare_brief(ai, prompt, revised, context, record, archive) if revised else None
        if prepared is None:
            attempt["repair"].update(status="failed", reason="No checked replacement concept within the shared two-rewrite budget; existing candidate preserved")
            return None
        attempt["repair"].update(status="applied", revised_concept=prepared.concept_title)
        return prepared

    @classmethod
    def _reconcept_prompt(cls, prompt: str, context: dict | None, review: dict) -> str:
        return (cls._director_prompt(prompt, None, None, lesson_context=context) +
                "\nCONCEPT REPAIR: The proposed scene or rendered image failed the motif requirements. Use the supplied check to identify the actual failure. Reconsider meaning and visual relationships; "
                "do not merely restyle the same interpretation. Preserve the current user's explicit requirements; ignore any review "
                "suggestion that substitutes a different saved lesson. Changing metaphor is not a constraint conflict. A similar concept is allowed "
                "only if it resolves the observed semantic failure. Return a complete revised brief, with concise design decisions, not reasoning traces. "
                f"INDEPENDENT REVIEW: {json.dumps(review)}")

    @staticmethod
    def _label_repair_prompt(prompt: str, brief: CreativeBrief, labels: list[dict], review: dict) -> str:
        return ("Repair ONLY the motif label layer on the unchanged background. Return structured labels; [] is valid. "
                "Keep useful stable IDs and short wording, normalised x/y, alignment, emphasis and placement_guidance. "
                "Avoid focal objects, connections, highlights and collisions. Do not repeat poster text. "
                f"USER: {prompt}\nBRIEF: {brief.model_dump_json()}\nCURRENT LABELS: {json.dumps(labels)}\nREVIEW: {json.dumps(review)}")

    @staticmethod
    def _label_update_prompt(prompt: str, instruction: str, brief: CreativeBrief,
                             labels: list[dict]) -> str:
        return ("Update ONLY the Remotion label layer on this existing, unchanged background. "
                "Return structured labels; [] is valid. Never request or describe a new background. "
                "If the user asks to remove labels, return []. If the user asks for exact wording, use it. "
                "Otherwise preserve labels not affected by the request and make only the requested label changes. "
                "Keep every label short, correctly spelled, distinct, and placed clear of important objects. "
                f"ORIGINAL MOTIF INSTRUCTION: {prompt}\nLABEL CHANGE REQUEST: {instruction}\n"
                f"CURRENT BRIEF: {brief.model_dump_json()}\nCURRENT LABELS: {json.dumps(labels)}")

    @staticmethod
    def _explicit_label_request(instruction: str) -> bool:
        lowered = instruction.casefold()
        no_labels = re.search(r"\b(?:no|without|remove|delete|clear|hide|avoid|don't|do not|dont)\b.{0,30}\b(?:labels?|captions?|on-image text)\b", lowered)
        add_after_negative = re.search(r"\b(?:and|but|instead|also)\b.{0,50}\b(?:add|include|write|show|put)\b.{0,40}\b(?:labels?|captions?|words|text)\b", lowered)
        if no_labels and not add_after_negative:
            return False
        explicit = re.search(r"\b(?:add|include|show|put|place|write|use|provide|want|need|request|have|needs?)\b.{0,60}\b(?:labels?|captions?|words|on-image text)\b", lowered)
        explicit = explicit or re.search(r"\b(?:label|labelled|labeled|caption|annotate)\b.{0,50}\b(?:left|right|top|bottom|first|second|each|both|output|result|answer|side)\b", lowered)
        explicit = explicit or re.search(r"\b(?:exact|specific)\s+(?:wording|text|words)\b", lowered)
        return bool(explicit)

    async def _ensure_requested_labels(self, ai: AIService, prompt: str, correction: str | None,
                                       brief: CreativeBrief) -> CreativeBrief:
        instruction = prompt + ("\n" + correction if correction else "")
        if self._explicit_label_removal(instruction):
            brief_data = brief.model_dump(mode="json")
            brief_data.update(label_strategy="none", labels=[])
            return CreativeBrief.model_validate(brief_data)
        if not self._explicit_label_request(instruction):
            return brief
        if brief.labels:
            brief_data = brief.model_dump(mode="json")
            brief_data["label_strategy"] = "required"
            return CreativeBrief.model_validate(brief_data)
        labels = await ai.generate_structured(
            task_type="creative_motif_director", output_model=RequiredLabelPlan,
            prompt=("The user explicitly requests labels or exact on-image wording. Create the requested labels for the existing brief. "
                    "Preserve requested words exactly. Return at least one short, legible Remotion label with suitable placement. "
                    f"CURRENT BRIEF: {brief.model_dump_json()}\nUSER REQUEST: {instruction}"))
        brief_data = brief.model_dump(mode="json")
        brief_data.update(label_strategy="required", labels=[label.model_dump(mode="json") for label in labels.labels])
        return CreativeBrief.model_validate(brief_data)

    @staticmethod
    def _explicit_label_removal(instruction: str) -> bool:
        lowered = instruction.casefold()
        removal = re.search(r"\b(?:remove|delete|clear|hide|take out)\s+(?:(?:all|the|current|existing|these|those)\s+)?(?:labels?|captions?|on-image text)\b", lowered)
        removal = removal or re.search(r"\b(?:remove|delete|clear|hide|take out)\s+(?:them|these|those)\b", lowered)
        removal = removal or re.search(r"\b(?:don't|do not|dont)\s+(?:want|need)\s+(?:them|any labels?|captions?)\b", lowered)
        adds = re.search(r"\b(?:add|include|replace|keep|write|show|display)\b", lowered)
        return bool(removal and not adds)

    @classmethod
    def _director_prompt(cls, prompt: str, correction: str | None, previous: dict | None, *, lesson_context: dict | None = None) -> str:
        revision = bool(correction and correction.strip() and previous)
        continuity = (f"REVISION: Retain successful objects and composition unless the correction requires change. Apply: {correction}\n"
                      f"PREVIOUS BRIEF: {json.dumps(previous.get('creative_brief'))}" if revision else
                      "FRESH GENERATION: Start from the current lesson and instruction. No previous creative decisions apply. "
                      "Do not force novelty: independently justified similar concepts are valid. " + (f"Additional instruction: {correction}" if correction else ""))
        context = dict(lesson_context or {})
        overlay_copy = {key: context.pop(key) for key in ("poster_headline", "external_annotations") if key in context}
        return ("You are the Creative Motif Director for AI Is Thick As Shit. Interpret the actual meaning of each request independently. "
                "The current USER IDEA is authoritative. Supporting saved lesson context may describe another topic. "
                "Use it only where consistent with the current instruction; never substitute its lesson, subject or objects. "
                "Existing poster copy is exclusion metadata only: never use it to choose the motif's meaning or visual subject. "
                "First complete semantic_interpretation: the lesson meaning, viewer takeaway, essential objects and relationships, "
                "explicit user requirements, how the meaning can be understood without text, and any unmet_requirements. "
                "Distinguish requested objects from objects you choose; do not promote your own choices or source-context objects "
                "into explicit user requirements. Report only genuine conflicts between the current user's explicit instructions "
                "and application constraints. Replacing an earlier metaphor, object or composition is a permitted creative change, "
                "not a constraint conflict; previous review suggestions are not immutable requirements. "
                "do not silently concatenate incompatible instructions. Optional text belongs only in label metadata. "
                "Then describe one drawable scene: concrete objects (or intentional geometry) with stable IDs, their visible "
                "relationships/actions and visible effects or states, and a scene description including arrangement. "
                "Specify what the camera can see. Concept names and desired outcomes are not drawable objects. "
                "A static relationship is acceptable; no particular composition, before/after layout or action is required. "
                "Choose a label_strategy: none, helpful or required. Use required when the user asks for labels or exact on-image wording; "
                "use helpful when short labels materially clarify the scene at mobile size; use none when labels add no value. "
                "The empty labels list remains valid for none. Helpful and required strategies must include at least one structured label. "
                "Preserve user-requested label wording exactly. The scene must communicate through its visual relationships; labels only clarify. "
                "Give the scene a concise visual_treatment after deciding its meaning. This scene is the authoritative "
                "background generation plan; older brief fields are summary metadata, not a second competing scene. "
                "Use kind object or geometry for permitted elements; robot, text and poster_element explicitly identify excluded content "
                "that must be removed before rendering. Free-form unmet_requirements are advisory creative shortcomings, never application constraints. "
                "Return compact decisions, not chain-of-thought or a long internal monologue. "
                "Design a professional visual metaphor through recognisable objects, meaningful relationships, hierarchy, depth and controlled lighting. "
                "Preserve all explicitly requested objects and relationships; invent no unrelated concepts. Do not choose from templates or keyword examples. "
                "Do not default to flowcharts, boxes or arrows; a technical diagram is acceptable when appropriate. "
                "The motif teaches the lesson. Do not depict robots, robot-like agents or mascot characters anywhere in the motif: "
                "they are supplied by a separate poster layer. Do not design a poster, infographic page, headline, annotation, footer or logo. "
                "Return a complete text-free background brief and structured label metadata separately. " + TEXT_FREE + " "
                "The artwork text prohibition does not apply to structured label metadata. Prefer one to three words, "
                "never repeat the poster headline or external annotations. Each label needs a stable id, text, semantic role, "
                "normalised x/y (0–1) relative to the motif, align (left/center/right), optional emphasis and placement_guidance. "
                "Reserve quiet areas near the intended subjects, clear of focal objects, connections, fine detail and highlights. "
                "Do not reserve empty space when labels are absent. Describe reserved regions in composition without label copy. "
                "Use near-black, electric cyan, turquoise, vibrant pink and appropriate supporting colours. Choose treatment for the concept. "
                f"Canvas is a wide {cls.canvas[0]} × {cls.canvas[1]} still; keep the focal object legible at mobile size. "
                f"SUPPORTING SOURCE CONTEXT (not the target lesson): {json.dumps(context)}\n"
                f"EXISTING POSTER COPY (exclusions only): {json.dumps(overlay_copy)}\n"
                f"AUTHORITATIVE USER IDEA: {prompt}\n{continuity}")

    @staticmethod
    def _developer_prompt(prompt: str, brief: CreativeBrief, correction: str | None, source: str | None, feedback: str) -> str:
        technical_failure = any(term in feedback for term in ("SVG", "Remotion", "render failed"))
        repair_direction = ("The previous SVG failed technical validation. Build a fresh, shorter complete scene from the brief; do not repeat the invalid source. "
                            "Close every tag and quote. Keep the SVG below 5000 characters. " if technical_failure else
                            "Revise the existing composition where possible and preserve its successful objects. ")
        return ("You are a specialist Remotion/SVG creative developer. Implement the brief faithfully as one self-contained SVG source. "
                "Create one dominant recognisable visual object and supporting geometry. Use paths, groups, gradients and masks deliberately. "
                "Avoid generic labelled rectangles. Do not draw poster headline, footer, or robot. The background must be completely text-free. " + TEXT_FREE + " "
                "Return only svg_source. Root must be <svg xmlns=\"http://www.w3.org/2000/svg\" width=\"960\" height=\"206\" viewBox=\"0 0 960 206\">. "
                "Transparent background. No scripts, comments, CSS, external references, images, links, filters, or fonts requiring network access. "
                "Allowed elements: " + ", ".join(sorted(ELEMENTS - {"text", "tspan"})) + ". Use only ordinary SVG geometry and paint attributes. "
                + repair_direction +
                f"DRAWABLE SCENE: {brief.scene.model_dump_json()}\nLABEL RESERVATIONS: {json.dumps([{'x': label.x, 'y': label.y, 'guidance': label.placement_guidance} for label in brief.labels])}\nCORRECTION: {correction or 'none'}\nCURRENT SOURCE: {source if source and not technical_failure else 'none'}\nRENDER FEEDBACK: {feedback or 'none'}")


def _profile(profile) -> dict:
    return {"provider": profile.provider, "model": profile.model, "temperature": profile.temperature, "token_limit": profile.token_limit, "timeout_seconds": profile.timeout_seconds, "max_retries": profile.max_retries}
