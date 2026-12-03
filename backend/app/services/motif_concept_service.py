"""Drawable scene contract and a small text-only check before spending image GPU time."""

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.errors import AIExecutionError
from app.services.ai_service import AIService


# Application-owned boundaries, not constraints invented by a creative model.
LAYER_RULES = {
    "text_free": "No writing, numbers, pseudo-writing or UI copy anywhere in the background; optional labels belong to Remotion.",
    "separate_robots": "No robots, robot-like agents or mascots in the motif; poster robots are composed elsewhere.",
    "motif_only": "Illustration only, without headline, annotations, logo, footer or full poster/infographic layout.",
}
FORBIDDEN_KINDS = {"text": "text_free", "robot": "separate_robots", "poster_element": "motif_only"}


class SceneObject(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,31}$")
    kind: Literal["object", "geometry", "robot", "text", "poster_element"]
    depiction: str = Field(min_length=1, max_length=250)


class SceneRelationship(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    source: str
    target: str
    visible_action_or_relationship: str = Field(min_length=1, max_length=300)
    visible_effect_or_state: str = Field(min_length=1, max_length=300)


class DrawableScene(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    description: str = Field(min_length=1, max_length=1000)
    objects: list[SceneObject] = Field(min_length=1, max_length=8)
    relationships: list[SceneRelationship] = Field(min_length=1, max_length=8)
    visual_treatment: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def valid_references(self):
        ids = [obj.id for obj in self.objects]
        if len(set(ids)) != len(ids):
            raise ValueError("Scene object IDs must be unique")
        if any(link.source not in ids or link.target not in ids for link in self.relationships):
            raise ValueError("Scene relationships must reference actual objects")
        return self

    def application_violations(self) -> list[str]:
        return sorted({FORBIDDEN_KINDS[obj.kind] for obj in self.objects if obj.kind in FORBIDDEN_KINDS})


class ConceptCheck(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    inferred_message: str = Field(min_length=1, max_length=500)
    objects_drawable: bool = Field(strict=True)
    relationships_visible: bool = Field(strict=True)
    meaning_supported: bool = Field(strict=True)
    explicit_requirements_preserved: bool = Field(strict=True)
    layer_compatible: bool = Field(strict=True)
    uncertainty: Literal["low", "medium", "high"]
    evidence: str = Field(min_length=1, max_length=600)
    issues: list[str] = Field(max_length=8)
    corrections: list[str] = Field(max_length=8)


class MotifConceptService:
    def __init__(self, session, registry):
        self.session, self.registry = session, registry

    async def check(self, instruction: str, scene: DrawableScene, labels: list[dict]) -> dict:
        violations = scene.application_violations()
        if violations:
            return {"status": "failed", "application_violations": violations,
                    "issues": ["The proposed scene explicitly includes excluded layer content"],
                    "corrections": [LAYER_RULES[key] for key in violations]}
        try:
            check = await AIService(self.session, self.registry).generate_structured(
                task_type="creative_motif_reviewer", output_model=ConceptCheck,
                prompt=("Check a proposed illustration before image generation. You receive only the drawable scene and current "
                        "user instruction, not the director's explanation of why the metaphor works or the saved poster context. "
                        "First state what message a viewer could infer from the specified objects and relationships. "
                        "Then check it against the current instruction. Abstract visual art is valid; do not require a literal diagram, "
                        "a fixed scene structure, a transformation or your preferred metaphor. Static spatial relationships can communicate meaning. "
                        "Objects must be depictable objects or geometry, not names of concepts or outcomes. Actions and effects must be visibly "
                        "specified rather than explained in prose outside the picture. Check the actual distinction the lesson teaches, "
                        "not mere presence of associated objects. Do not invent missing details to make a weak plan pass. "
                        "Empty labels are valid when they add no value. If the user explicitly requests labels or exact on-image wording, "
                        "require matching labels in the structured label layer and fail the plan when those labels are missing. "
                        "When comparing processes, check whether short labels are needed to make each side and its result clear at poster size. "
                        "Optional labels may clarify actual objects, but cannot substitute for absent visual relationships. "
                        "Check only requirements actually stated by the user, not assumed exclusivity. Relevant supporting objects, comparisons "
                        "and contrasts are allowed unless explicitly prohibited; do not invent a restriction that only named objects may appear. "
                        "Ignore parenthetical claims about what an object represents: meaning must follow from its specified visible properties. "
                        "Invisible ease, friction, cost or hypothetical movement is not visual evidence unless visibly expressed. "
                        "Check the fixed layer rules. A rejected earlier scene or a change of metaphor "
                        "is not an application constraint. Use short evidence, concrete issues and actionable corrections, not internal reasoning. "
                        f"DRAWABLE SCENE: {scene.model_dump_json()}\nOPTIONAL LABELS: {json.dumps(labels)}\n"
                        f"FIXED APPLICATION LAYER RULES: {json.dumps(LAYER_RULES)}\nCURRENT INSTRUCTION: {instruction}"))
        except AIExecutionError as error:
            return {"status": "unavailable", "reason": str(error)[:400],
                    "issues": ["The concept could not be verified; no image generation is authorised by this check"], "corrections": []}
        passed = (check.objects_drawable and check.relationships_visible and check.meaning_supported and
                  check.explicit_requirements_preserved and check.layer_compatible and check.uncertainty != "high")
        result = check.model_dump()
        result.update(status="passed" if passed else "failed", application_violations=[])
        if not passed and not result["issues"]:
            result["issues"] = [check.evidence]
        if not passed and not result["corrections"]:
            result["corrections"] = ["Revise the observable scene to address: " + check.evidence]
        return result
