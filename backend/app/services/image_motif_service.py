"""Generate a detailed local image, then package it as a self-contained SVG motif."""

import base64
import io
import json
import secrets
import uuid
from time import monotonic, perf_counter

import httpx
from PIL import Image
from sqlalchemy.orm import Session

from app.ai.registry import ProviderRegistry
from app.config import AppConfig
from app.errors import ConflictError
from app.schemas.visual import CreativeMotif
from app.services.ai_profile_service import AIProfileService
from app.services.ai_service import AIService
from app.services.motif_review_service import MotifReviewService, candidate_rank, repair_kind, review_status
from app.services.creative_motif_service import CreativeBrief, CreativeMotifService, LabelPlan, TEXT_FREE, CONCEPT_REWRITE_LIMIT, _profile


SIZE = (1152, 512)


class ImageMotifService(CreativeMotifService):
    canvas = SIZE

    def __init__(self, session: Session, registry: ProviderRegistry, config: AppConfig) -> None:
        super().__init__(session, registry, config)

    async def generate(self, prompt: str, *, correction: str | None = None, previous_id: str | None = None, lesson_context: dict | None = None) -> CreativeMotif:
        self._review_context = lesson_context or {}
        started = perf_counter()
        generation_id = uuid.uuid4().hex
        archive = self.config.data_path / "motif_generations" / generation_id
        archive.mkdir(parents=True, exist_ok=False)
        director = AIProfileService(self.session, self.registry).get("creative_motif_director")
        reviewer = AIProfileService(self.session, self.registry).get("creative_motif_reviewer")
        request_mode = "revision" if correction and correction.strip() and previous_id else "fresh"
        previous = self._read(previous_id) if request_mode == "revision" else None
        record = {
            "generation_id": generation_id, "kind": "creative_image", "prompt": prompt,
            "correction": correction, "previous_generation_id": previous_id,
            "request_mode": request_mode, "lesson_context": self._review_context,
            "status": "developing_concept", "canvas": list(SIZE),
            "models": {"director": _profile(director), "image": {"provider": "local_comfyui", "model": "z_image_turbo_bf16.safetensors", "workflow": "z_image_turbo.json"}, "reviewer": _profile(reviewer), "concept_reviewer": _profile(reviewer)},
            "concept_limits": {"max_checks": CONCEPT_REWRITE_LIMIT + 1, "max_rewrites": CONCEPT_REWRITE_LIMIT},
            "attempts": [],
        }
        self._write(archive, record)
        try:
            ai = AIService(self.session, self.registry)
            brief = await ai.generate_structured(
                task_type="creative_motif_director", output_model=CreativeBrief,
                prompt=self._director_prompt(prompt, correction, previous, lesson_context=lesson_context))
            brief = await self._ensure_requested_labels(ai, prompt, correction, brief)
            record.update(director_status="passed", director_usage=ai.last_usage,
                          creative_brief=brief.model_dump(mode="json"), semantic_interpretation=brief.semantic_interpretation.model_dump())
            self._write(archive, record)
            prepared = await self._prepare_brief(ai, prompt, brief, lesson_context, record, archive)
            if prepared is None:
                raise ConflictError(f"No drawable motif concept passed the preflight check. Generation {generation_id} retains the checks; no image was generated.")
            brief = prepared
            record.update(creative_brief=brief.model_dump(mode="json"), semantic_interpretation=brief.semantic_interpretation.model_dump(), status="rendering")
            self._write(archive, record)
            workflow_template = json.loads((self.config.remotion_project_path / "workflows" / "z_image_turbo.json").read_text())
            feedback = ""
            best = None
            for number in range(1, 4):
                image_prompt = self._image_prompt(prompt, brief, correction, feedback)
                workflow = json.loads(json.dumps(workflow_template))
                seed = secrets.randbits(32)
                workflow["57:27"]["inputs"]["text"] = image_prompt
                workflow["57:13"]["inputs"].update(width=SIZE[0], height=SIZE[1])
                workflow["57:3"]["inputs"]["seed"] = seed
                workflow["9"]["inputs"]["filename_prefix"] = f"ait-motif-{generation_id}-{number}"
                (archive / f"candidate-{number}-workflow.json").write_text(json.dumps(workflow, indent=2))
                attempt = {"number": number, "seed": seed, "image_prompt": image_prompt,
                           "creative_brief": brief.model_dump(mode="json"),
                           "workflow_file": f"candidate-{number}-workflow.json", "render_status": "pending"}
                record["attempts"].append(attempt)
                self._write(archive, record)
                try:
                    png = await self._render_image(workflow)
                finally:
                    attempt["gpu_offload"] = getattr(self, "_offload_status", {"status": "unavailable"})
                    self._write(archive, record)
                with Image.open(io.BytesIO(png)) as image:
                    image.load()
                    if image.size != SIZE:
                        raise ConflictError(f"Image generator returned {image.size}, expected {SIZE}")
                    if image.format != "PNG":
                        raise ConflictError("Image generator did not return a PNG")
                png_name = f"candidate-{number}.png"
                svg_name = f"candidate-{number}.svg"
                background_name = f"candidate-{number}-background.png"
                source = self._embedded_svg(png)
                (archive / background_name).write_bytes(png)
                (archive / svg_name).write_text(source)
                attempt.update(render_status="passed", background_file=background_name, source_file=svg_name,
                               technical_review={"passed": True, "dimensions": list(SIZE)})
                background_review = await self._review_image(png, prompt, reviewer, brief=brief)
                attempt["background_review"] = background_review
                labels = brief.labels
                label_attempts = []
                review = background_review
                if labels:
                    # Render requested/useful labels even when the background
                    # review failed, so both layers remain visible for review.
                    # A bad background still fails the combined review and is
                    # sent back through the normal image-repair path.
                    for label_number in range(3):
                        labels_data = [label.model_dump() for label in labels]
                        composite_name = f"candidate-{number}-labels-{label_number}.png"
                        if labels:
                            try:
                                self._render(source, archive / composite_name, labels=labels_data, canvas=SIZE)
                                combined = (archive / composite_name).read_bytes()
                                review = await self._review_image(combined, prompt, reviewer, brief=brief, labels=labels_data)
                            except ConflictError as error:
                                if "Motif labels cannot fit" not in str(error):
                                    raise
                                combined = png
                                (archive / composite_name).write_bytes(combined)
                                review = {"status": "failed", "failure_layer": "labels", "issues": [str(error)],
                                          "corrections": ["Reduce label count or shorten wording so all labels fit without collisions"]}

                        else:
                            combined = png
                            review = background_review
                        label_attempts.append({"labels": labels_data, "visual_review": review, "png_file": composite_name if labels else background_name})
                        (archive / png_name).write_bytes(combined)
                        if review["status"] != "failed" or repair_kind(review) != "labels" or label_number == 2:
                            break
                        repaired = await ai.generate_structured(
                            task_type="creative_motif_director", output_model=LabelPlan,
                            prompt=self._label_repair_prompt(prompt, brief, labels_data, review))
                        labels = repaired.labels
                else:
                    (archive / png_name).write_bytes(png)
                attempt.update(png_file=png_name, labels=[label.model_dump() for label in labels],
                               label_attempts=label_attempts, visual_review=review)
                rank = candidate_rank(review)
                if best is None or rank > best[0]:
                    best = (rank, number)
                    record.update(selected_attempt=number, selected_png=png_name, selected_source=svg_name,
                                  selected_background=background_name, labels=attempt["labels"],
                                  status=review_status(review), selected_review=review,
                                  creative_brief=attempt["creative_brief"], semantic_interpretation=brief.semantic_interpretation.model_dump(),
                                  selection_rationale=self._selection_reason(review))
                self._write(archive, record)
                # Exhausted label-only repairs should stay reviewable, not regenerate artwork.
                if review["status"] != "failed" or repair_kind(review) in {"labels", "reviewer"} or number == 3:
                    break
                feedback = "; ".join(review.get("corrections") or review.get("issues") or ["Resolve the observed visual failure"])
                attempt["repair"] = {"classification": repair_kind(review), "changes": feedback}
                if repair_kind(review) == "conceptual":
                    revised = await self._reconsider_brief(ai, prompt, lesson_context, review, attempt, record=record, archive=archive)
                    if revised is None:
                        self._write(archive, record)
                        break
                    brief = revised
                    feedback = ""
                self._write(archive, record)
            record["generation_duration_ms"] = round((perf_counter() - started) * 1000)
            self._write(archive, record)
            return CreativeMotif(kind="creative_image", title=record["creative_brief"]["concept_title"],
                                 generation_id=generation_id, review_status=record["status"])
        except Exception as error:
            record.update(status="failed", error=str(error)[:1000], generation_duration_ms=round((perf_counter() - started) * 1000))
            self._write(archive, record)
            raise

    @staticmethod
    def _image_prompt(prompt: str, brief: CreativeBrief, correction: str | None, feedback: str) -> str:
        # The checked scene is the single source of visual instructions. Do not
        # paste the abstract lesson/headline or director explanation into pixels.
        ImageMotifService._check_brief(brief)
        scene = brief.scene
        parts = [scene.description]
        parts.extend(obj.depiction for obj in scene.objects)
        for link in scene.relationships:
            parts.extend([link.visible_action_or_relationship, link.visible_effect_or_state])
        parts += [scene.visual_treatment,
                  "Brand colour guidance: near-black, electric cyan, turquoise and vibrant pink, subordinate to clear meaning.",
                  TEXT_FREE, "Full-bleed illustration only. No robots, robot-like agents or mascot characters anywhere. Respect quiet regions for later overlays. No poster layout, infographic page, speech bubbles, chat bubbles or word balloons.",
                  feedback or ""]
        return " ".join(dict.fromkeys(part.strip() for part in parts if part.strip()))

    @staticmethod
    def _embedded_svg(png: bytes) -> str:
        encoded = base64.b64encode(png).decode("ascii")
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{SIZE[0]}" height="{SIZE[1]}" '
                f'viewBox="0 0 {SIZE[0]} {SIZE[1]}"><image width="{SIZE[0]}" height="{SIZE[1]}" '
                f'href="data:image/png;base64,{encoded}"/></svg>')

    async def _render_image(self, workflow: dict) -> bytes:
        try:
            return await self._run_image(workflow)
        finally:
            # ComfyUI keeps weights cached on the GPU by default. Release them
            # before Ollama review/other jobs, even if generation/download fails.
            try:
                async with httpx.AsyncClient(timeout=15) as client:
                    response = await client.post(f"{self.config.comfyui_base_url.rstrip('/')}/free",
                                                 json={"unload_models": True, "free_memory": True})
                    response.raise_for_status()
                self._offload_status = {"status": "requested"}
            except httpx.HTTPError as error:
                self._offload_status = {"status": "failed", "reason": str(error)[:300]}

    async def _run_image(self, workflow: dict) -> bytes:
        base = self.config.comfyui_base_url.rstrip("/")
        deadline = monotonic() + self.config.comfyui_timeout_seconds
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                queued = await client.post(f"{base}/prompt", json={"prompt": workflow, "client_id": uuid.uuid4().hex})
                queued.raise_for_status()
                prompt_id = queued.json()["prompt_id"]
                while monotonic() < deadline:
                    history = await client.get(f"{base}/history/{prompt_id}")
                    history.raise_for_status()
                    item = history.json().get(prompt_id)
                    if item:
                        if item.get("status", {}).get("status_str") == "error":
                            raise ConflictError("Local image generation failed; inspect ComfyUI's queue for details")
                        images = item.get("outputs", {}).get("9", {}).get("images", [])
                        if images:
                            output = images[0]
                            response = await client.get(f"{base}/view", params={"filename": output["filename"], "subfolder": output.get("subfolder", ""), "type": output.get("type", "output")})
                            response.raise_for_status()
                            if len(response.content) > 15_000_000:
                                raise ConflictError("Generated image exceeds the size limit")
                            return response.content
                    import asyncio
                    await asyncio.sleep(1)
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise ConflictError(f"Local image generator is unavailable: {str(error)[:300]}. Start ComfyUI at {base}.") from error
        raise ConflictError("Local image generation timed out")

    async def _review_image(self, png: bytes, prompt: str, reviewer, *, brief: CreativeBrief | None = None, labels: list[dict] | None = None) -> dict:
        return await MotifReviewService(self.config).evaluate(
            png, prompt, reviewer, context=getattr(self, "_review_context", {}), labels=labels)
