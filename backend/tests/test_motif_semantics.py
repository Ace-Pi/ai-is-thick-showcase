"""Workflow regressions, not claims about a model's actual visual judgement."""

import io
import json
from copy import deepcopy
from types import SimpleNamespace

import httpx
import pytest

pytestmark = pytest.mark.usefixtures("accepted_motif_concept")
from PIL import Image

from app.ai.registry import ProviderRegistry
from app.main import create_app
from app.models import Base
from app.services.creative_motif_service import CreativeBrief, CreativeMotifService
from app.services.image_motif_service import ImageMotifService, SIZE
from app.services.motif_review_service import MotifReviewService, SCORE_KEYS, candidate_rank
from app.services.seed_service import seed_database
from test_creative_motif import BRIEF, SVG
from test_image_motif import LABEL, PASS
from test_m5_visual import FakeVisualProvider

LESSON = "AI needs a map (source of truth), not magic."
OBSERVATION = {
    "depicts": "A polished glowing object surrounded by decorative particles",
    "objects": ["glowing object", "particles"],
    "relationships": ["Particles surround the object without a visible causal connection"],
    "apparent_message": "Advanced technology looks impressive",
    "ambiguity": "The image does not show what the object does or why it matters",
    "visual_details": "Sharp geometry, cyan light, pink accents, dark background; central object dominates",
    "confidence": "medium", "background_text_free": True,
    "text_fragments": [], "robots_present": False, "poster_layout_present": False,
}


def assessment(*, succeeds=False):
    return {
        "essential_objects_present": True, "relationships_coherent": succeeds,
        "lesson_communicated": succeeds, "semantic_evidence_source": "visual_relationships", "constraint_violations": [], "uncertainty": "low" if succeeds else "high",
        **{key: {"value": 5 if key != "semantic_clarity" or succeeds else 2,
                 "evidence": f"Observed {key}: " + ("the source visibly constrains the result" if succeeds else "the glowing object is clear but its role is unexplained")}
           for key in SCORE_KEYS},
        "failure_category": "none" if succeeds else "conceptual", "issues": [], "corrections": [],
        "decision_reason": "The relation visibly communicates the lesson" if succeeds else "Attractive objects have no visible relationship to a trusted source",
    }


@pytest.fixture
def png():
    stream = io.BytesIO()
    Image.new("RGB", SIZE, "#123456").save(stream, format="PNG")
    return stream.getvalue()


def mock_reviewer(monkeypatch, responses):
    requests = []
    iterator = iter(responses)
    client_class = httpx.AsyncClient
    def handle(request):
        requests.append(json.loads(request.content))
        response = next(iterator)
        return httpx.Response(200, json={"response": json.dumps(response)})
    monkeypatch.setattr("app.services.motif_review_service.httpx.AsyncClient",
                        lambda **kwargs: client_class(transport=httpx.MockTransport(handle), **kwargs))
    return requests


REVIEWER = SimpleNamespace(provider="ollama", model="local-vision", temperature=.1, token_limit=1600, timeout_seconds=5)


@pytest.mark.anyio
async def test_blind_observation_precedes_comparison_and_rejects_beautiful_semantic_failure(app_config, monkeypatch, png):
    requests = mock_reviewer(monkeypatch, [OBSERVATION, assessment()])
    service = ImageMotifService(None, None, app_config)
    service._review_context = {"summary": "A trusted reference constrains decisions"}
    review = await service._review_image(png, LESSON, REVIEWER, brief=CreativeBrief.model_validate(BRIEF))
    assert len(requests) == 2
    assert "images" in requests[0] and "images" not in requests[1]
    assert LESSON not in requests[0]["prompt"]
    assert BRIEF["visual_metaphor"] not in requests[0]["prompt"] + requests[1]["prompt"]
    assert LESSON in requests[1]["prompt"]
    assert OBSERVATION["apparent_message"] in requests[1]["prompt"]
    assert review["visual_quality"] == 5
    assert review["semantic_review"]["status"] == "failed"
    assert review["status"] == "failed" and review["repair_classification"] == "conceptual"
    assert review["issues"] and review["corrections"] and review["score_evidence"]
    assert requests[1]["format"]["$defs"]["SupportedScore"]["properties"]["value"]["maximum"] == 5


@pytest.mark.anyio
@pytest.mark.parametrize("invalid", [95, "5", 5.0, None])
async def test_invalid_scores_get_one_reviewer_repair_not_a_semantic_pass(app_config, monkeypatch, png, invalid):
    # 95 reproduces the out-of-range response in archive 4910003cf3be46b8b92c85f2b16e421b.
    bad = assessment(succeeds=True)
    bad["semantic_clarity"]["value"] = invalid
    requests = mock_reviewer(monkeypatch, [OBSERVATION, bad, bad])
    review = await MotifReviewService(app_config).evaluate(png, LESSON, REVIEWER)
    assert len(requests) == 3
    assert review["status"] == "invalid"
    assert review["semantic_review"]["status"] == "unverified"
    assert review["repair_classification"] == "reviewer"
    assert "integer scores from 1 to 5" in requests[-1]["prompt"]


@pytest.mark.anyio
async def test_corrected_review_scores_can_pass_only_after_validation(app_config, monkeypatch, png):
    bad = assessment(succeeds=True)
    bad["visual_quality"]["value"] = 95
    mock_reviewer(monkeypatch, [OBSERVATION, bad, assessment(succeeds=True)])
    result = await MotifReviewService(app_config).evaluate(png, LESSON, REVIEWER)
    assert result["status"] == "passed"
    assert result["review_calls"][1]["status"] == "invalid"
    assert result["review_calls"][2]["status"] == "validated"


@pytest.mark.anyio
async def test_background_writing_overrides_all_high_scores(app_config, monkeypatch, png):
    mock_reviewer(monkeypatch, [{**OBSERVATION, "background_text_free": False}, assessment(succeeds=True)])
    result = await MotifReviewService(app_config).evaluate(png, LESSON, REVIEWER)
    assert result["status"] == "failed" and result["failure_category"] == "background_text"


@pytest.mark.anyio
async def test_missing_or_unavailable_reviewer_never_gets_success(app_config, png):
    review = await MotifReviewService(app_config).evaluate(png, LESSON, None)
    assert review["status"] == "unavailable"
    assert candidate_rank(review) < candidate_rank({**PASS, "semantic_clarity": 4})


class RecordingProvider(FakeVisualProvider):
    def __init__(self):
        super().__init__()
        self.calls = []
    async def generate_structured(self, **kwargs):
        self.calls.append(kwargs)
        return await super().generate_structured(**kwargs)


@pytest.fixture
def generation_env(app_config, monkeypatch, png):
    provider = RecordingProvider()
    app = create_app(app_config, ProviderRegistry([provider]))
    Base.metadata.create_all(app.state.db.engine)
    backgrounds = []
    async def render(_self, workflow):
        backgrounds.append(workflow)
        return png
    async def review(*args, **kwargs):
        return PASS
    monkeypatch.setattr(ImageMotifService, "_render_image", render)
    monkeypatch.setattr(ImageMotifService, "_review_image", review)
    with app.state.db.session() as session:
        seed_database(session, app_config)
        yield ImageMotifService(session, app.state.ai_registry, app_config), provider, backgrounds
    app.state.db.dispose()


@pytest.mark.anyio
@pytest.mark.parametrize("lesson", [LESSON, "Confidence is not evidence.", "Small reversible decisions make learning cheaper."])
async def test_fresh_generation_keeps_archive_link_but_never_inherits_concept(generation_env, lesson):
    service, provider, _ = generation_env
    provider.outcomes = [{**BRIEF, "concept_title": "PriorConceptSentinel"}, BRIEF]
    first = await service.generate("A different lesson")
    first_record = service.archive(first.generation_id)
    second = await service.generate(lesson, previous_id=first.generation_id, lesson_context={"summary": "Source-backed lesson"})
    call = provider.calls[1]["prompt"]
    assert "PriorConceptSentinel" not in call
    assert "PREVIOUS BRIEF" not in call
    assert lesson in call and "Source-backed lesson" in call
    record = service.archive(second.generation_id)
    assert record["previous_generation_id"] == first.generation_id and record["request_mode"] == "fresh"
    assert service.archive(first.generation_id) == first_record
    assert record["semantic_interpretation"] and record["selection_rationale"]


@pytest.mark.anyio
async def test_revision_preserves_brief_and_applies_correction(generation_env):
    service, provider, _ = generation_env
    provider.outcomes = [{**BRIEF, "concept_title": "PriorConceptSentinel"}, BRIEF]
    first = await service.generate(LESSON)
    second = await service.generate(LESSON, correction="Make the source more prominent", previous_id=first.generation_id)
    assert "PriorConceptSentinel" in provider.calls[1]["prompt"]
    assert "Make the source more prominent" in provider.calls[1]["prompt"]
    assert service.archive(second.generation_id)["request_mode"] == "revision"


@pytest.mark.anyio
@pytest.mark.parametrize("category", ["conceptual", "execution", "missing_objects", "relationships", "hierarchy", "background_text"])
async def test_semantic_failures_rebrief_but_execution_failures_keep_concept(generation_env, monkeypatch, category):
    service, provider, backgrounds = generation_env
    revised = deepcopy(BRIEF)
    revised["concept_title"] = "A newly considered concept"
    provider.outcomes = [BRIEF] + ([revised] if category == "conceptual" else [])
    reviews = iter([{**PASS, "status": "failed", "failure_category": category,
                     "semantic_clarity": 2, "issues": ["Meaning is unclear"], "corrections": ["Make the causal relationship visible"]},
                    {**PASS, "semantic_clarity": 4}])
    async def review(*args, **kwargs):
        return next(reviews)
    monkeypatch.setattr(ImageMotifService, "_review_image", review)
    motif = await service.generate(LESSON)
    record = service.archive(motif.generation_id)
    assert len(backgrounds) == 2
    assert len(provider.calls) == (2 if category == "conceptual" else 1)
    assert record["attempts"][0]["repair"]["classification"] == ("conceptual" if category == "conceptual" else "execution")
    assert record["selected_attempt"] == 2
    if category == "conceptual":
        assert "CONCEPT REPAIR" in provider.calls[1]["prompt"]
        assert record["attempts"][1]["creative_brief"] != record["attempts"][0]["creative_brief"]
    else:
        assert record["attempts"][1]["creative_brief"] == record["attempts"][0]["creative_brief"]


@pytest.mark.anyio
@pytest.mark.parametrize("status", ["unavailable", "invalid"])
async def test_reviewer_failure_keeps_candidate_unverified_without_image_retry(generation_env, monkeypatch, status):
    service, provider, backgrounds = generation_env
    provider.outcomes = [BRIEF]
    async def review(*args, **kwargs):
        return {"status": status, "failure_category": "reviewer", "reason": "Review could not be validated"}
    monkeypatch.setattr(ImageMotifService, "_review_image", review)
    motif = await service.generate(LESSON)
    assert motif.review_status == "review_unavailable"
    assert len(backgrounds) == 1 and len(provider.calls) == 1
    assert service.archive(motif.generation_id)["selected_review"]["status"] == status


@pytest.mark.anyio
async def test_creative_shortcomings_do_not_become_fatal_application_constraints(generation_env):
    service, provider, backgrounds = generation_env
    brief = deepcopy(BRIEF)
    brief["semantic_interpretation"]["constraint_conflicts"] = ["Previous generated image used static blocks instead of modular/connected components."]
    provider.outcomes = [brief]
    motif = await service.generate(LESSON)
    assert len(backgrounds) == 1
    assert service.archive(motif.generation_id)["concept_checks"][0]["reported_unmet_requirements"]


def test_prompt_prioritises_relationships_over_style_and_never_contains_label_copy():
    brief = CreativeBrief.model_validate({**BRIEF, "labels": [{**LABEL, "text": "OverlayOnlySentinel"}]})
    prompt = ImageMotifService._image_prompt(LESSON, brief, None, "")
    assert prompt.index(brief.scene.relationships[0].visible_action_or_relationship) < prompt.index(brief.scene.visual_treatment)
    assert "OverlayOnlySentinel" not in prompt
    assert "concept_title" not in prompt and "semantic_interpretation" not in prompt


def test_abstract_metaphor_not_rejected_when_independent_evidence_supports_it(app_config):
    from app.services.motif_review_service import VisualObservation, SemanticReview
    observation = VisualObservation.model_validate({**OBSERVATION, "confidence": "high",
        "apparent_message": "A constrained field of possibilities converges into a consistent outcome"})
    result = MotifReviewService(app_config)._decision(observation, SemanticReview.model_validate(assessment(succeeds=True)), False)
    assert result["status"] == "passed"


@pytest.mark.anyio
async def test_combined_typography_failure_targets_labels_not_comfyui(app_config, monkeypatch, png):
    bad = assessment(succeeds=True)
    bad.update(failure_category="labels", issues=["Overlay obscures the subject"], corrections=["Move the overlay"])
    mock_reviewer(monkeypatch, [OBSERVATION, bad])
    result = await MotifReviewService(app_config).evaluate(png, LESSON, REVIEWER, labels=[LABEL])
    assert result["failure_layer"] == "labels" and result["repair_classification"] == "labels"


@pytest.mark.anyio
async def test_label_only_writing_defect_never_requests_background_repair(app_config, monkeypatch, png):
    mock_reviewer(monkeypatch, [{**OBSERVATION, "background_text_free": False}, assessment(succeeds=True)])
    result = await MotifReviewService(app_config).evaluate(png, LESSON, REVIEWER, labels=[LABEL])
    assert result["failure_category"] == "labels"


@pytest.mark.anyio
async def test_http_reviewer_failure_is_archived_as_unverified(app_config, monkeypatch, png):
    client_class = httpx.AsyncClient
    def handle(request):
        raise httpx.ConnectError("offline", request=request)
    monkeypatch.setattr("app.services.motif_review_service.httpx.AsyncClient",
                        lambda **kwargs: client_class(transport=httpx.MockTransport(handle), **kwargs))
    result = await MotifReviewService(app_config).evaluate(png, LESSON, REVIEWER)
    assert result["status"] == "unavailable"
    assert result["semantic_review"]["status"] == "unverified"
    assert len(result["review_calls"]) == 1


@pytest.mark.anyio
async def test_legacy_archive_still_renders_and_remains_linked(generation_env, png):
    service, provider, _ = generation_env
    old_id = "1" * 32
    directory = service.config.data_path / "motif_generations" / old_id
    directory.mkdir(parents=True)
    (directory / "legacy.png").write_bytes(png)
    old_record = {"generation_id": old_id, "selected_png": "legacy.png", "creative_brief": {"labels": ["old text"]}}
    (directory / "record.json").write_text(json.dumps(old_record))
    assert service.image_path(old_id).read_bytes() == png
    provider.outcomes = [BRIEF]
    motif = await service.generate(LESSON, previous_id=old_id)
    assert service.archive(motif.generation_id)["previous_generation_id"] == old_id
    assert service.archive(old_id) == old_record


@pytest.mark.anyio
async def test_vector_generation_uses_same_semantic_repair_and_fresh_rules(app_config, monkeypatch):
    provider = RecordingProvider()
    app = create_app(app_config, ProviderRegistry([provider]))
    Base.metadata.create_all(app.state.db.engine)
    with app.state.db.session() as session:
        seed_database(session, app_config)
        provider.outcomes = [BRIEF, {"svg_source": SVG}, {**BRIEF, "concept_title": "Reconsidered"}, {"svg_source": SVG}]
        def render(_self, _source, output, **kwargs):
            Image.new("RGBA", (960, 206), "#123456").save(output)
        reviews = iter([{**PASS, "status": "failed", "failure_category": "conceptual", "corrections": ["Show why the source affects the result"]}, PASS])
        async def review(*args, **kwargs):
            return next(reviews)
        monkeypatch.setattr(CreativeMotifService, "_render", render)
        monkeypatch.setattr(CreativeMotifService, "_review", review)
        service = CreativeMotifService(session, app.state.ai_registry, app_config)
        motif = await service.generate(LESSON)
        record = service.archive(motif.generation_id)
        assert record["request_mode"] == "fresh" and record["selected_attempt"] == 2
        assert record["attempts"][0]["repair"]["classification"] == "conceptual"
        assert "CONCEPT REPAIR" in provider.calls[2]["prompt"]
        assert "CURRENT SOURCE: none" in provider.calls[3]["prompt"]
        assert record["creative_brief"]["concept_title"] == "Reconsidered"
    app.state.db.dispose()


@pytest.mark.anyio
async def test_failed_concept_repair_preserves_reviewable_candidate(generation_env, monkeypatch):
    from app.errors import AIExecutionError
    from app.services.ai_service import AIService
    service, provider, backgrounds = generation_env
    provider.outcomes = [BRIEF]
    generate = AIService.generate_structured
    async def failing_repair(self, **kwargs):
        if "CONCEPT REPAIR" in kwargs["prompt"]:
            raise AIExecutionError("Director unavailable during repair")
        return await generate(self, **kwargs)
    async def review(*args, **kwargs):
        return {**PASS, "status": "failed", "failure_category": "conceptual", "corrections": ["Reconsider the meaning"]}
    monkeypatch.setattr(AIService, "generate_structured", failing_repair)
    monkeypatch.setattr(ImageMotifService, "_review_image", review)
    motif = await service.generate(LESSON)
    record = service.archive(motif.generation_id)
    assert motif.review_status == "needs_user_review" and len(backgrounds) == 1
    assert record["attempts"][0]["repair"]["status"] == "failed"
    assert service.image_path(motif.generation_id).is_file()


@pytest.mark.anyio
async def test_meaningful_optional_labels_can_complete_an_otherwise_clear_background(generation_env, monkeypatch):
    service, provider, backgrounds = generation_env
    provider.outcomes = [{**BRIEF, "labels": [LABEL]}]
    async def review(*args, **kwargs):
        return PASS if kwargs.get("labels") else {**PASS, "status": "failed", "failure_category": "conceptual", "semantic_clarity": 3}
    def render(_self, _source, output, **kwargs):
        Image.new("RGB", SIZE, "#123456").save(output)
    monkeypatch.setattr(ImageMotifService, "_review_image", review)
    monkeypatch.setattr(ImageMotifService, "_render", render)
    motif = await service.generate(LESSON)
    assert motif.review_status == "passed" and len(backgrounds) == 1
    assert service.archive(motif.generation_id)["labels"] == [LABEL]


@pytest.mark.parametrize("failure", ["low_observation_confidence", "high_review_uncertainty", "incoherent_relationships"])
def test_uncertainty_and_relationship_gaps_override_perfect_scores(app_config, failure):
    from app.services.motif_review_service import VisualObservation, SemanticReview
    observed = deepcopy(OBSERVATION)
    reviewed = assessment(succeeds=True)
    if failure == "low_observation_confidence":
        observed["confidence"] = "low"
    elif failure == "high_review_uncertainty":
        reviewed["uncertainty"] = "high"
    else:
        reviewed["relationships_coherent"] = False
    result = MotifReviewService(app_config)._decision(VisualObservation.model_validate(observed), SemanticReview.model_validate(reviewed), False)
    assert result["status"] == "failed"
    assert result["semantic_review"]["status"] == "failed"


@pytest.mark.parametrize("detected,audit,evidence_source,expected", [
    ({"text_fragments": ["Confidence is not evidence.", "Tool"], "robots_present": True}, [], "generated_copy", "forbidden_content"),
    ({"depicts": "A robot holding a world map surrounded by text blocks", "robots_present": True, "text_fragments": ["Unreadable text blocks"]}, ["text", "robots", "poster_layout"], "speculation", "forbidden_content"),
    ({"text_fragments": ["Illegible pseudo-writing on a document"]}, [], "visual_relationships", "background_text"),
])
def test_reported_constraint_defects_override_text_free_boolean_and_high_scores(app_config, detected, audit, evidence_source, expected):
    # Reproduces false approvals in 2ec60660... and 9addced7...:
    # visible writing and robots were described while background_text_free was true.
    from app.services.motif_review_service import VisualObservation, SemanticReview
    observed = VisualObservation.model_validate({**OBSERVATION, **detected, "background_text_free": True})
    reviewed = SemanticReview.model_validate({**assessment(succeeds=True), "constraint_violations": audit,
                                            "semantic_evidence_source": evidence_source})
    result = MotifReviewService(app_config)._decision(observed, reviewed, False)
    assert result["status"] == "failed" and result["failure_category"] == expected
    assert result["background_text_free"] is False
    assert result["constraint_violations"] and result["issues"] and result["corrections"]


@pytest.mark.anyio
async def test_saved_source_and_poster_copy_cannot_replace_current_evaluation_target(app_config, monkeypatch, png):
    instruction = "Small reversible decisions make learning cheaper."
    context = {"title": "Make it show evidence through tools", "poster_headline": "AI Needs a Map"}
    requests = mock_reviewer(monkeypatch, [OBSERVATION, assessment()])
    result = await MotifReviewService(app_config).evaluate(png, instruction, REVIEWER, context=context)
    assert instruction in requests[1]["prompt"]
    assert context["title"] not in requests[1]["prompt"]
    assert context["poster_headline"] not in requests[1]["prompt"]
    assert result["status"] == "failed"


def test_director_separates_authoritative_instruction_source_and_overlay_exclusions():
    prompt = ImageMotifService._director_prompt("Small reversible decisions make learning cheaper.", None, None,
        lesson_context={"title": "Make it show evidence through tools", "poster_headline": "AI Needs a Map"})
    assert 'EXISTING POSTER COPY (exclusions only): {"poster_headline": "AI Needs a Map"}' in prompt
    assert 'SUPPORTING SOURCE CONTEXT (not the target lesson): {"title": "Make it show evidence through tools"}' in prompt
    assert "AUTHORITATIVE USER IDEA: Small reversible decisions make learning cheaper." in prompt
    assert "Replacing an earlier metaphor, object or composition is a permitted creative change" in prompt
    assert "Do not depict robots" in prompt


@pytest.mark.parametrize("source", ["generated_copy", "speculation", "approved_labels_and_visuals"])
def test_unapproved_written_copy_cannot_establish_semantic_success(app_config, source):
    from app.services.motif_review_service import VisualObservation, SemanticReview
    result = MotifReviewService(app_config)._decision(VisualObservation.model_validate(OBSERVATION),
        SemanticReview.model_validate({**assessment(succeeds=True), "semantic_evidence_source": source}), False)
    assert result["semantic_review"]["status"] == "failed" and result["status"] == "failed"


def test_unsupported_audit_claims_do_not_become_image_repair_instructions(app_config):
    from app.services.motif_review_service import VisualObservation, SemanticReview
    observed = VisualObservation.model_validate(OBSERVATION)
    reviewed = SemanticReview.model_validate({**assessment(), "constraint_violations": ["text", "robots"],
        "corrections": ["Remove the robots and text"]})
    result = MotifReviewService(app_config)._decision(observed, reviewed, False)
    assert result["status"] == "failed" and result["repair_classification"] == "conceptual"
    assert result["constraint_violations"] == []
    assert result["constraint_audit"]["unsupported"] == ["robots", "text"]
    assert "Remove the robots and text" not in result["corrections"]


def test_contradictory_audit_cannot_receive_verified_pass(app_config):
    from app.services.motif_review_service import VisualObservation, SemanticReview
    result = MotifReviewService(app_config)._decision(VisualObservation.model_validate(OBSERVATION),
        SemanticReview.model_validate({**assessment(succeeds=True), "constraint_violations": ["robots"]}), False)
    assert result["status"] == "invalid" and result["semantic_review"]["status"] == "unverified"
    assert result["repair_classification"] == "reviewer"


def test_actual_remotion_label_copy_is_allowed_but_extra_generated_copy_is_not(app_config):
    from app.services.motif_review_service import VisualObservation, SemanticReview
    observation = VisualObservation.model_validate({**OBSERVATION, "text_fragments": [LABEL["text"]], "background_text_free": False})
    review = SemanticReview.model_validate({**assessment(succeeds=True), "semantic_evidence_source": "approved_labels_and_visuals"})
    service = MotifReviewService(app_config)
    assert service._decision(observation, review, True, labels=[LABEL])["status"] == "passed"
    observation.text_fragments.append("Extra generated writing")
    result = service._decision(observation, review, True, labels=[LABEL])
    assert result["status"] == "failed" and result["repair_classification"] == "labels"
