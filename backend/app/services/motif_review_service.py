"""Image-first motif review. No director explanation enters either review stage."""

import base64
import io
import json
import unicodedata
from typing import Literal

import httpx
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from app.ai.ollama import _sanitize_schema


class ReviewData(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class VisualObservation(ReviewData):
    depicts: str = Field(min_length=1, max_length=1000)
    objects: list[str] = Field(min_length=1, max_length=12)
    relationships: list[str] = Field(min_length=1, max_length=12)
    apparent_message: str = Field(min_length=1, max_length=800)
    ambiguity: str = Field(min_length=1, max_length=600)
    visual_details: str = Field(min_length=1, max_length=800)
    confidence: Literal["low", "medium", "high"]
    # Whole motif canvas, including objects and foreground speech bubbles.
    background_text_free: bool
    text_fragments: list[str] = Field(max_length=12)
    robots_present: bool
    poster_layout_present: bool


class SupportedScore(ReviewData):
    value: int = Field(strict=True, ge=1, le=5)
    evidence: str = Field(min_length=1, max_length=600)


class SemanticReview(ReviewData):
    essential_objects_present: bool
    relationships_coherent: bool
    lesson_communicated: bool
    semantic_evidence_source: Literal["visual_relationships", "approved_labels_and_visuals", "generated_copy", "speculation"]
    constraint_violations: list[Literal["text", "robots", "poster_layout"]] = Field(max_length=3)
    uncertainty: Literal["low", "medium", "high"]
    prompt_adherence: SupportedScore
    visual_quality: SupportedScore
    composition: SupportedScore
    readability: SupportedScore
    brand_compatibility: SupportedScore
    semantic_clarity: SupportedScore
    failure_category: Literal["none", "conceptual", "execution", "missing_objects", "relationships", "hierarchy", "background_text", "forbidden_content", "labels"]
    issues: list[str] = Field(max_length=8)
    corrections: list[str] = Field(max_length=8)
    decision_reason: str = Field(min_length=1, max_length=400)


SCORE_KEYS = ("prompt_adherence", "visual_quality", "composition", "readability", "brand_compatibility", "semantic_clarity")


def repair_kind(review: dict) -> str:
    if review.get("status") in {"unavailable", "invalid"}:
        return "reviewer"
    declared = review.get("constraint_audit", {}).get("reported_failure_category") or review.get("failure_category")
    if declared == "conceptual":
        return "conceptual"
    if declared == "labels":
        return "labels"
    # A robot/text exclusion may be the top-level category while the underlying
    # lesson also failed. Repair meaning first rather than resampling a bad plan.
    if review.get("semantic_review", {}).get("status") == "failed":
        return "conceptual"
    if review.get("failure_layer") == "labels":
        return "labels"
    return "execution"


def candidate_rank(review: dict) -> tuple:
    # Unreviewed attractive artwork can never outrank a verified semantic pass.
    return ({"passed": 3, "failed": 2, "unavailable": 1, "invalid": 0}.get(review.get("status"), 0),
            review.get("semantic_clarity", 0), sum(review.get(key, 0) for key in SCORE_KEYS))


def review_status(review: dict) -> str:
    return {"passed": "passed", "unavailable": "review_unavailable", "invalid": "review_unavailable"}.get(review.get("status"), "needs_user_review")


class MotifReviewService:
    def __init__(self, config):
        self.config = config

    async def evaluate(self, png: bytes, instruction: str, reviewer, *, context: dict | None = None,
                       labels: list[dict] | None = None) -> dict:
        if reviewer is None or reviewer.provider != "ollama":
            return {"status": "unavailable", "failure_category": "reviewer", "reason": "A local Ollama vision reviewer is required", "repair_classification": "reviewer", "semantic_review": {"status": "unverified"}, "aesthetic_review": {"status": "unverified"}}
        with Image.open(io.BytesIO(png)) as image:
            image.thumbnail((960, 512), Image.Resampling.LANCZOS)
            stream = io.BytesIO()
            image.save(stream, format="PNG")
        encoded = base64.b64encode(stream.getvalue()).decode()
        calls = []
        observation = None
        try:
            observation = await self._request(
                VisualObservation,
                "Use one or two short sentences per prose field and brief list entries. Inspect only this image. You have no explanation of the intended lesson. Report what is visibly depicted, "
                "the main objects and approximate positions, their visible spatial/causal relationships, and the message an unfamiliar viewer could infer. "
                "Include visible lighting, palette, legibility, composition and any rendering defects in visual_details. Describe uncertainty honestly; do not invent purpose, object names or connections unsupported by pixels. "
                "Abstract or artistic meaning is valid when visually supported. In ambiguity state what cannot be inferred, "
                "or 'No material ambiguity' with a specific reason. Check the ENTIRE image, including foreground objects, "
                "speech bubbles, screens, documents and borders. Background means the complete motif image layer, not "
                "just the scenery behind objects. Populate text_fragments with visible words or descriptions of unreadable glyphs; "
                "readable text and illegible pseudo-writing both violate a text-free image. Report robots_present and "
                "poster_layout_present independently of quality: robots are supplied by a separate poster layer. "
                + ("This is a background: it must contain no writing." if labels is None else
                   "This is a combined image: clean application-rendered labels are expected. Flag writing elsewhere as background text."),
                reviewer, calls, image=encoded)
            assessment = await self._request(
                SemanticReview,
                "The ORIGINAL INSTRUCTION is the authoritative lesson being evaluated. Compare the observations with that instruction alone. "
                "Do not substitute another saved lesson or a poster headline for the user's current instruction. "
                "You do not have the director's intended explanation. Judge object presence, coherent relationships and "
                "lesson communication separately. Attractive artwork and recognisable objects alone do not establish meaning. "
                "Accept understandable abstract metaphors; do not demand literal diagrams or your preferred aesthetic. "
                "All scores are strict integers on a 1–5 scale: 1 absent/unusable, 2 major gaps, 3 partial/ambiguous, "
                "4 clear with minor limitations, 5 exceptionally clear with specific visible evidence. Never use percentages. "
                "For EVERY score supply one short sentence of evidence grounded in the observations, not the intended concept. "
                "Semantic clarity measures the lesson, independently of visual quality. Preserve uncertainty when more than one "
                "meaning is plausible. Provide concrete issues and actionable corrections for failures. "
                "Audit constraints independently of scores and of the background_text_free boolean. If observations mention "
                "speech-bubble copy, text blocks, writing or glyphs, include text in constraint_violations even if the boolean says true. "
                "Include robots or poster_layout when those forbidden elements are reported. "
                "Never reward generated words for explaining the lesson. State semantic_evidence_source: visual_relationships, "
                "approved_labels_and_visuals (only when expected overlay labels are supplied), generated_copy, or speculation. "
                "Classify incorrect meaning as conceptual; appropriate concept poorly drawn as execution, missing_objects, "
                "relationships or hierarchy; accidental writing as background_text; overlay placement/readability as labels. "
                "Use none only when all criteria pass. A request to change the metaphor is conceptual, not execution. "
                f"ORIGINAL INSTRUCTION: {instruction}\n"
                f"INDEPENDENT OBSERVATIONS: {observation.model_dump_json()}\n"
                f"EXPECTED OVERLAY LABELS: {json.dumps(labels)}",
                reviewer, calls)
        except ReviewFailure as error:
            return {"status": error.status, "failure_category": "reviewer", "repair_classification": "reviewer",
                    "reason": str(error), "review_calls": calls,
                    "observations": observation.model_dump() if observation else None,
                    "semantic_review": {"status": "unverified"}, "aesthetic_review": {"status": "unverified"}}
        result = self._decision(observation, assessment, labels is not None, labels=labels)
        result["review_calls"] = calls
        return result

    async def _request(self, model, prompt, reviewer, calls, *, image=None):
        # One schema repair at most per stage, never another image generation.
        for attempt in range(2):
            payload = {"model": reviewer.model, "prompt": prompt, "format": _sanitize_schema(model.model_json_schema()),
                       "stream": False, "think": False,
                       "options": {"temperature": reviewer.temperature, "num_predict": min(reviewer.token_limit, 1600)}}
            if image:
                payload["images"] = [image]
            try:
                async with httpx.AsyncClient(timeout=reviewer.timeout_seconds) as client:
                    response = await client.post(f"{self.config.ollama_base_url.rstrip('/')}/api/generate", json=payload)
                    response.raise_for_status()
                    value = model.model_validate_json(response.json()["response"])
                calls.append({"stage": model.__name__, "attempt": attempt + 1, "status": "validated"})
                return value
            except httpx.HTTPError as error:
                calls.append({"stage": model.__name__, "attempt": attempt + 1, "status": "unavailable"})
                raise ReviewFailure("unavailable", f"Local reviewer unavailable ({type(error).__name__})") from error
            except (ValueError, KeyError, TypeError) as error:
                calls.append({"stage": model.__name__, "attempt": attempt + 1, "status": "invalid", "validation_error": str(error)[:500]})
                if attempt:
                    raise ReviewFailure("invalid", "Reviewer response failed the structured contract after one repair; semantic success is unverified") from error
                prompt += "\nYour response failed validation. Return the exact requested schema, all required evidence, and integer scores from 1 to 5. " + str(error)[:400]

    def _decision(self, observation, assessment, combined, *, labels: list[dict] | None = None):
        threshold = self.config.creative_vision_min_score
        scores = {key: getattr(assessment, key).value for key in SCORE_KEYS}
        # Only detected content is a hard fact. The comparison model may invent
        # violations even when its supplied observation explicitly reports none.
        normalise = lambda value: " ".join(unicodedata.normalize("NFKC", value).casefold().split())
        approved_text = {normalise(label["text"]) for label in (labels or [])} if combined else set()
        fragments = observation.text_fragments
        unexpected_text = [text for text in fragments if normalise(text) not in approved_text]
        violations = set()
        if unexpected_text or (not observation.background_text_free and not (fragments and not unexpected_text)):
            violations.add("text")
        if observation.robots_present:
            violations.add("robots")
        if observation.poster_layout_present:
            violations.add("poster_layout")
        unsupported_audit = set(assessment.constraint_violations) - violations
        text_free = "text" not in violations
        supported_meaning = (assessment.semantic_evidence_source == "visual_relationships" or
                             (combined and assessment.semantic_evidence_source == "approved_labels_and_visuals"))
        semantic_pass = (supported_meaning and assessment.lesson_communicated and assessment.relationships_coherent and
                         assessment.uncertainty != "high" and observation.confidence != "low" and scores["semantic_clarity"] >= threshold)
        passed = (semantic_pass and assessment.essential_objects_present and not violations and
                  all(score >= threshold for score in scores.values()) and assessment.failure_category == "none")
        category = assessment.failure_category
        if violations:
            category = ("forbidden_content" if violations & {"robots", "poster_layout"} else
                        "labels" if combined else "background_text")
        elif category == "none" and not passed:
            category = "conceptual" if not semantic_pass else "execution"
        # A label-only claim cannot cause repeated typography repairs on an unlabelled image.
        if category == "labels" and not combined:
            category = "conceptual"
        issues, corrections = list(assessment.issues), list(assessment.corrections)
        if violations:
            issues.append("Motif layer violates required exclusions: " + ", ".join(sorted(violations)))
            corrections.append("Remove " + ", ".join(sorted(violations)) + " from the entire motif image; keep all poster layers separate.")
        if not supported_meaning:
            issues.append("Lesson meaning relies on generated copy or unsupported inference, not the allowed visual layers")
            corrections.append("Communicate the current instruction through visible relationships; use only optional Remotion labels for clarification")
        if not passed:
            if not issues:
                issues.append(assessment.decision_reason)
            if not corrections:
                corrections.append("Address the observed failure: " + assessment.decision_reason)
        result = {**scores, "status": "passed" if passed else "failed", "threshold": threshold,
                  "background_text_free": text_free, "constraint_violations": sorted(violations),
                  "essential_objects_present": assessment.essential_objects_present,
                  "failure_category": category, "failure_layer": "labels" if category == "labels" else "background",
                  "issues": issues, "corrections": corrections, "decision_reason": assessment.decision_reason,
                  "observations": observation.model_dump(),
                  "semantic_review": {"status": "passed" if semantic_pass else "failed", "score": scores["semantic_clarity"],
                                      "uncertainty": assessment.uncertainty, "lesson_communicated": assessment.lesson_communicated,
                                      "relationships_coherent": assessment.relationships_coherent,
                                      "evidence_source": assessment.semantic_evidence_source},
                  "aesthetic_review": {"status": "passed" if all(scores[key] >= threshold for key in
                      ("visual_quality", "composition", "readability", "brand_compatibility")) else "failed",
                      "scores": {key: scores[key] for key in ("visual_quality", "composition", "readability", "brand_compatibility")}},
                  "score_evidence": {key: getattr(assessment, key).evidence for key in SCORE_KEYS}}
        result["constraint_audit"] = {"reported_failure_category": assessment.failure_category, "reported": assessment.constraint_violations,
                                      "unsupported": sorted(unsupported_audit), "unexpected_text": unexpected_text}
        if unsupported_audit:
            result["issues"].append("Comparison reported exclusions unsupported by its image observations: " + ", ".join(sorted(unsupported_audit)))
            # A valid semantic failure still routes to concept repair, without
            # forwarding invented text/robot removal requests. An otherwise pass
            # cannot be verified while the review contradicts its observations.
            if semantic_pass and assessment.essential_objects_present and not violations and all(score >= threshold for score in scores.values()):
                result.update(status="invalid", failure_category="reviewer",
                              reason="Constraint audit contradicts the independent observation")
                result["semantic_review"]["status"] = "unverified"
            if not violations:
                result["corrections"] = ["Address the current instruction's observed semantic or execution failure; do not add or remove content absent from the independent observation"]
        result["repair_classification"] = repair_kind(result) if result["status"] != "passed" else "none"
        return result


class ReviewFailure(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
