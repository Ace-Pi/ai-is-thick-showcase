"""Preflight/routing tests use mocked models; no assertions about real image quality."""

import io
import json
from copy import deepcopy

import pytest
from PIL import Image
from pydantic import ValidationError

from app.ai.registry import ProviderRegistry
from app.errors import AIExecutionError, ConflictError
from app.main import create_app
from app.models import Base
from app.services.ai_service import AIService
from app.services.creative_motif_service import CreativeBrief, CreativeMotifService
from app.services.image_motif_service import ImageMotifService, SIZE
from app.services.motif_concept_service import DrawableScene, MotifConceptService
from app.services.motif_review_service import repair_kind
from app.services.seed_service import seed_database
from test_creative_motif import BRIEF, SVG
from test_image_motif import LABEL, PASS
from test_motif_semantics import RecordingProvider

LESSON = "Small reversible decisions make learning cheaper."
CHECK = {"inferred_message": "A local change can be undone without rebuilding the surrounding structure",
         "objects_drawable": True, "relationships_visible": True, "meaning_supported": True,
         "explicit_requirements_preserved": True, "layer_compatible": True, "uncertainty": "low",
         "evidence": "The described removable segment changes independently of the intact structure",
         "issues": [], "corrections": []}
BAD_CHECK = {**CHECK, "objects_drawable": False, "meaning_supported": False,
             "evidence": "Low Cost Indicator names a desired outcome rather than a depictable object",
             "issues": ["The requested lesson is not visible in the described scene"],
             "corrections": ["Specify concrete objects and a visible relationship explaining reversible local change"]}
SEMANTIC_FAIL = {**PASS, "status": "failed", "failure_category": "forbidden_content", "failure_layer": "background",
                 "constraint_violations": ["robots"], "semantic_review": {"status": "failed"},
                 "issues": ["A robot holding a map does not explain reversible decisions"],
                 "corrections": ["Reconsider the visible relationship and remove the robot"]}


@pytest.fixture
def concept_env(app_config, monkeypatch):
    provider = RecordingProvider()
    app = create_app(app_config, ProviderRegistry([provider]))
    Base.metadata.create_all(app.state.db.engine)
    stream = io.BytesIO()
    Image.new("RGB", SIZE, "#123456").save(stream, format="PNG")
    renders = []
    async def render(_self, workflow):
        # All provider calls already made at the moment the GPU would be used.
        renders.append({"workflow": workflow, "model_calls_before_render": len(provider.calls)})
        return stream.getvalue()
    async def review(*args, **kwargs):
        return {**PASS, "semantic_review": {"status": "passed"}}
    monkeypatch.setattr(ImageMotifService, "_render_image", render)
    monkeypatch.setattr(ImageMotifService, "_review_image", review)
    with app.state.db.session() as session:
        seed_database(session, app_config)
        yield ImageMotifService(session, app.state.ai_registry, app_config), provider, renders
    app.state.db.dispose()


def changed_brief():
    brief = deepcopy(BRIEF)
    brief["concept_title"] = "An independently adjustable segment"
    brief["scene"]["description"] = "A removable segment is partly withdrawn while the surrounding connected structure remains intact."
    brief["semantic_interpretation"]["constraint_conflicts"] = ["Previous generated image used static blocks instead of modular/connected components."]
    return brief


@pytest.mark.anyio
async def test_rejects_weak_plan_and_revises_before_first_gpu_job(concept_env):
    service, provider, renders = concept_env
    weak = deepcopy(BRIEF)
    weak["scene"]["objects"][0]["depiction"] = "Low Cost Indicator"
    provider.outcomes = [weak, BAD_CHECK, changed_brief(), CHECK]
    motif = await service.generate(LESSON)
    record = service.archive(motif.generation_id)
    assert [c["check"]["status"] for c in record["concept_checks"]] == ["failed", "passed"]
    assert len(renders) == 1 and renders[0]["model_calls_before_render"] == 4
    assert len(record["concept_rewrites"]) == 1
    assert record["creative_brief"]["scene"] == changed_brief()["scene"]
    # The actual checker receives only scene/labels/target, not an explanation.
    assert "VIEWER INTERPRETATION" not in provider.calls[1]["prompt"]
    assert BRIEF["viewer_interpretation"] not in provider.calls[1]["prompt"]
    assert LESSON in provider.calls[1]["prompt"]
    assert record["concept_checks"][1]["reported_unmet_requirements"]


@pytest.mark.anyio
async def test_shared_preflight_budget_stops_bad_concepts_without_rendering(concept_env):
    service, provider, renders = concept_env
    provider.outcomes = [BRIEF, BAD_CHECK, changed_brief(), BAD_CHECK, BRIEF, BAD_CHECK]
    with pytest.raises(ConflictError, match="No drawable motif concept passed"):
        await service.generate(LESSON)
    records = list((service.config.data_path / "motif_generations").glob("*/record.json"))
    record = json.loads(records[0].read_text())
    assert len(record["concept_checks"]) == 3 and len(record["concept_rewrites"]) == 2
    assert record["attempts"] == [] and renders == []
    assert not list(records[0].parent.glob("*.png"))


@pytest.mark.anyio
async def test_unavailable_concept_check_never_spends_image_gpu(concept_env, monkeypatch):
    service, provider, renders = concept_env
    provider.outcomes = [BRIEF]
    async def unavailable(*args, **kwargs):
        return {"status": "unavailable", "reason": "Local concept reviewer is offline", "issues": [], "corrections": []}
    monkeypatch.setattr(MotifConceptService, "check", unavailable)
    with pytest.raises(ConflictError, match="preflight"):
        await service.generate(LESSON)
    assert not renders and len(provider.calls) == 1


@pytest.mark.anyio
async def test_director_failure_has_no_unchecked_placeholder_fallback(concept_env, monkeypatch):
    service, _, renders = concept_env
    async def fail(*args, **kwargs):
        raise AIExecutionError("Director failed")
    monkeypatch.setattr(AIService, "generate_structured", fail)
    with pytest.raises(AIExecutionError):
        await service.generate(LESSON)
    assert not renders


@pytest.mark.anyio
@pytest.mark.parametrize("kind,rule", [("robot", "separate_robots"), ("text", "text_free"), ("poster_element", "motif_only")])
async def test_application_rules_reject_explicit_forbidden_plan_without_model_call(concept_env, kind, rule):
    service, provider, _ = concept_env
    scene = deepcopy(BRIEF["scene"])
    scene["objects"][0]["kind"] = kind
    result = await MotifConceptService(service.session, service.registry).check(LESSON, DrawableScene.model_validate(scene), [])
    assert result["status"] == "failed" and result["application_violations"] == [rule]
    assert provider.calls == []


@pytest.mark.anyio
async def test_positive_forbidden_plan_is_replaced_before_image_prompt(concept_env):
    service, provider, renders = concept_env
    bad = deepcopy(BRIEF)
    bad["scene"]["objects"][0].update(kind="robot", depiction="RobotPositiveSentinel")
    provider.outcomes = [bad, changed_brief(), CHECK]  # known exclusion needs no reviewer call
    motif = await service.generate(LESSON)
    record = service.archive(motif.generation_id)
    assert len(renders) == 1
    assert "RobotPositiveSentinel" not in record["attempts"][0]["image_prompt"]
    assert record["concept_checks"][0]["check"]["application_violations"] == ["separate_robots"]


@pytest.mark.anyio
async def test_meaning_failure_overrides_robot_exclusion_and_rechecks_new_concept(concept_env, monkeypatch):
    service, provider, renders = concept_env
    provider.outcomes = [BRIEF, CHECK, changed_brief(), CHECK]
    reviews = iter([SEMANTIC_FAIL, PASS])
    async def review(*args, **kwargs):
        return next(reviews)
    monkeypatch.setattr(ImageMotifService, "_review_image", review)
    motif = await service.generate(LESSON)
    record = service.archive(motif.generation_id)
    assert len(renders) == 2 and len(record["concept_checks"]) == 2
    assert record["attempts"][0]["repair"]["classification"] == "conceptual"
    assert record["attempts"][0]["creative_brief"]["scene"] != record["attempts"][1]["creative_brief"]["scene"]
    assert motif.review_status == "passed"


@pytest.mark.anyio
async def test_execution_repair_keeps_checked_scene_and_does_not_recheck(concept_env, monkeypatch):
    service, provider, renders = concept_env
    provider.outcomes = [BRIEF, CHECK]
    reviews = iter([{**PASS, "status": "failed", "failure_category": "background_text", "constraint_violations": ["text"],
                     "semantic_review": {"status": "passed"}, "corrections": ["Remove incidental writing"]}, PASS])
    async def review(*args, **kwargs):
        return next(reviews)
    monkeypatch.setattr(ImageMotifService, "_review_image", review)
    motif = await service.generate(LESSON)
    record = service.archive(motif.generation_id)
    assert len(renders) == 2 and len(record["concept_checks"]) == 1
    assert record.get("concept_rewrites", []) == []
    assert record["attempts"][0]["creative_brief"] == record["attempts"][1]["creative_brief"]


@pytest.mark.anyio
async def test_rewrite_budget_is_shared_between_preflight_and_render_repairs(concept_env, monkeypatch):
    service, provider, renders = concept_env
    provider.outcomes = [BRIEF, BAD_CHECK, changed_brief(), CHECK, BRIEF, CHECK]
    async def review(*args, **kwargs):
        return SEMANTIC_FAIL
    monkeypatch.setattr(ImageMotifService, "_review_image", review)
    motif = await service.generate(LESSON)
    record = service.archive(motif.generation_id)
    assert len(record["concept_rewrites"]) == 2 and len(record["concept_checks"]) == 3
    assert len(renders) == 2 and len(provider.calls) == 6
    assert motif.review_status == "needs_user_review" and service.image_path(motif.generation_id).is_file()


@pytest.mark.anyio
async def test_label_only_repair_keeps_preflight_scene_and_background(concept_env, monkeypatch):
    service, provider, renders = concept_env
    provider.outcomes = [{**BRIEF, "labels": [LABEL]}, CHECK, {"labels": [{**LABEL, "y": .1}]}]
    count = 0
    async def review(*args, **kwargs):
        nonlocal count
        count += 1
        return {**PASS, "status": "failed", "failure_category": "labels", "failure_layer": "labels", "semantic_review": {"status": "failed"}, "corrections": ["Move the label"]} if count == 2 else PASS
    def render(_self, _source, output, **kwargs):
        Image.new("RGB", SIZE, "#123456").save(output)
    monkeypatch.setattr(ImageMotifService, "_review_image", review)
    monkeypatch.setattr(ImageMotifService, "_render", render)
    motif = await service.generate(LESSON)
    record = service.archive(motif.generation_id)
    assert len(renders) == 1 and len(record["concept_checks"]) == 1
    assert record.get("concept_rewrites", []) == []
    assert record["labels"][0]["y"] == .1


@pytest.mark.anyio
async def test_vector_path_also_checks_concept_even_when_vision_is_disabled(concept_env, monkeypatch):
    service, provider, _ = concept_env
    provider.outcomes = [BRIEF, CHECK, {"svg_source": SVG}]
    def render(_self, _source, output, **kwargs):
        Image.new("RGBA", (960, 206), "#123456").save(output)
    monkeypatch.setattr(CreativeMotifService, "_render", render)
    vector = CreativeMotifService(service.session, service.registry, service.config)
    motif = await vector.generate(LESSON)
    record = vector.archive(motif.generation_id)
    assert record["preflight_status"] == "passed" and len(record["concept_checks"]) == 1
    assert motif.review_status == "review_unavailable"  # pixel review still explicitly disabled


def test_static_abstract_relationships_are_valid_without_forced_transformation():
    scene = DrawableScene.model_validate({"description": "Two geometric forms balance around a common centre.",
        "objects": [{"id": "forms", "kind": "geometry", "depiction": "Two offset geometric forms"}],
        "relationships": [{"source": "forms", "target": "forms", "visible_action_or_relationship": "The forms balance at equal distances",
                           "visible_effect_or_state": "Their shared centre remains stable"}], "visual_treatment": "Soft diffuse illumination"})
    assert scene.application_violations() == []
    bad = scene.model_dump()
    bad["relationships"][0]["source"] = "invented"
    with pytest.raises(ValidationError):
        DrawableScene.model_validate(bad)


def test_compiler_uses_checked_scene_and_not_abstract_slogan_or_old_style():
    brief = deepcopy(BRIEF)
    brief["visual_metaphor"] = "OldMetaphorSentinel"
    brief["colour_and_lighting"] = "OldStyleSentinel"
    prompt = ImageMotifService._image_prompt("Confidence is not evidence.", CreativeBrief.model_validate(brief), None, "")
    assert brief["scene"]["description"] in prompt
    assert "Confidence is not evidence." not in prompt and "OldMetaphorSentinel" not in prompt and "OldStyleSentinel" not in prompt


@pytest.mark.parametrize("review,expected", [
    (SEMANTIC_FAIL, "conceptual"),
    ({**SEMANTIC_FAIL, "failure_category": "background_text"}, "conceptual"),
    ({**SEMANTIC_FAIL, "failure_category": "labels", "failure_layer": "labels"}, "labels"),
    ({**SEMANTIC_FAIL, "semantic_review": {"status": "passed"}}, "execution"),
])
def test_repair_priority_is_application_owned(review, expected):
    assert repair_kind(review) == expected


@pytest.mark.anyio
async def test_combined_meaning_failure_rebriefs_before_attempting_label_repairs(concept_env, monkeypatch):
    service, provider, renders = concept_env
    initial = {**BRIEF, "labels": [LABEL]}
    revised = {**changed_brief(), "labels": [LABEL]}
    provider.outcomes = [initial, CHECK, revised, CHECK]
    reviews = iter([PASS, {**SEMANTIC_FAIL, "failure_category": "labels", "failure_layer": "labels",
                          "constraint_audit": {"reported_failure_category": "conceptual"}}, PASS, PASS])
    async def review(*args, **kwargs):
        return next(reviews)
    def render(_self, _source, output, **kwargs):
        Image.new("RGB", SIZE, "#123456").save(output)
    monkeypatch.setattr(ImageMotifService, "_review_image", review)
    monkeypatch.setattr(ImageMotifService, "_render", render)
    motif = await service.generate(LESSON)
    record = service.archive(motif.generation_id)
    assert len(renders) == 2 and len(record["concept_rewrites"]) == 1
    assert len(record["attempts"][0]["label_attempts"]) == 1
    assert record["labels"] == [LABEL]


def test_legacy_conflict_reports_are_read_as_advisory_unmet_requirements():
    brief = deepcopy(BRIEF)
    brief["semantic_interpretation"]["constraint_conflicts"] = ["Previous image used static blocks"]
    parsed = CreativeBrief.model_validate(brief)
    assert parsed.semantic_interpretation.unmet_requirements == ["Previous image used static blocks"]
    assert "unmet_requirements" in parsed.model_dump()["semantic_interpretation"]
    assert "constraint_conflicts" not in parsed.model_dump()["semantic_interpretation"]
