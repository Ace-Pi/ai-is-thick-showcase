import json
import zipfile
from io import BytesIO
from pathlib import Path

import pytest

pytestmark = pytest.mark.usefixtures("accepted_motif_concept")
from PIL import Image
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import select

from app.services.creative_motif_service import CreativeMotifService, validate_svg, recover_truncated_svg
from app.ai.registry import ProviderRegistry
from app.config import AppConfig
from app.main import create_app
from app.models import Base, ContentPackage, VisualConcept, Asset, PosterTemplate
from app.services.seed_service import seed_database
from test_m5_visual import FakeVisualProvider


BRIEF = {
    "concept_title": "Tangled paths", "core_message": "Guidance turns confusion into a useful path.",
    "semantic_interpretation": {"lesson_meaning": "Guidance turns confusion into a useful path.",
        "viewer_takeaway": "Guidance makes the path clear.", "essential_objects": [],
        "essential_relationships": ["Guidance turns confusion into a useful path"], "explicit_requirements": [],
        "text_free_communication": "The guided route visibly resolves the tangle", "constraint_conflicts": []},
    "scene": {"description": "Tangled metallic wires on the left enter a rigid guide rail and emerge as one clear route on the right.",
        "objects": [{"id": "wires", "kind": "object", "depiction": "Looping metallic wires"},
                    {"id": "rail", "kind": "object", "depiction": "Rigid guide rail holding one continuous route"}],
        "relationships": [{"source": "wires", "target": "rail", "visible_action_or_relationship": "The looping wires enter the narrow guide rail",
                           "visible_effect_or_state": "One separated continuous route emerges from the guide"}],
        "visual_treatment": "Metallic materials, pink to cyan lighting on near-black, with the separated route brightest"},
    "visual_metaphor": "Tangled wires resolving into one route", "focal_object": "A luminous pathway",
    "supporting_objects": ["tangled wires", "guide rail"], "composition": "The tangle fills the left; one route emerges on the right.",
    "spatial_relationships": "The guide rail crosses the tangle and points to the route.",
    "visual_hierarchy": "The route is brightest.", "colour_and_lighting": "Pink to cyan on near black.",
    "depth_and_material": "Layered metallic wire with soft highlights.", "labels": [],
    "avoid": ["flowchart boxes"], "viewer_interpretation": "Guidance makes the path clear."
}
SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="206" viewBox="0 0 960 206"><defs><linearGradient id="route"><stop offset="0%" stop-color="#ff2d8d"/><stop offset="100%" stop-color="#61e2d2"/></linearGradient></defs><path d="M 25 140 C 180 10 300 190 450 90 S 700 70 930 100" fill="none" stroke="url(#route)" stroke-width="12"/></svg>'


@pytest.mark.parametrize("unsafe", [
    '<svg viewBox="0 0 960 206"><script>alert(1)</script></svg>',
    '<svg viewBox="0 0 960 206"><image href="https://example.com/x.png"/></svg>',
    '<svg viewBox="0 0 960 206"><path d="M0 0" fill="url(https://example.com/x)"/></svg>',
    '<!DOCTYPE svg><svg viewBox="0 0 960 206"/>',
])
def test_rejects_executable_or_external_svg(unsafe):
    with pytest.raises(ValueError):
        validate_svg(unsafe)


def test_safe_svg_comments_are_removed_before_rendering():
    source = SVG.replace("<path", "<!-- A descriptive drawing note -->\n<path")
    result = validate_svg(source)
    assert "<!--" not in result
    assert "<path" in result


def test_only_a_safe_truncated_svg_prefix_can_be_recovered():
    truncated = SVG.replace("</svg>", '<path d="M 100')
    recovered = recover_truncated_svg(truncated)
    assert recovered is not None
    assert recovered.endswith("</svg>")
    assert recover_truncated_svg('<svg viewBox="0 0 960 206"><script>alert(1)') is None


@pytest.mark.anyio
async def test_each_generation_archives_brief_source_png_and_review(app_config: AppConfig, monkeypatch):
    provider = FakeVisualProvider()
    app = create_app(app_config, ProviderRegistry([provider]))
    Base.metadata.create_all(app.state.db.engine)
    with app.state.db.session() as session:
        seed_database(session, app_config)
        provider.outcomes = [BRIEF, {"svg_source": SVG}]
        def render(_self, _source, output: Path, **_kwargs):
            Image.new("RGBA", (960, 206), "#ff2d8d").save(output)
        monkeypatch.setattr(CreativeMotifService, "_render", render)
        service = CreativeMotifService(session, app.state.ai_registry, app_config)
        motif = await service.generate("Show tangled output becoming a clear route")
        archive = app_config.data_path / "motif_generations" / motif.generation_id
        record = json.loads((archive / "record.json").read_text())
        assert record["creative_brief"]["visual_metaphor"] == BRIEF["visual_metaphor"]
        assert (archive / record["selected_source"]).read_text() == SVG
        assert Image.open(archive / record["selected_png"]).size == (960, 206)
        assert record["attempts"][0]["technical_review"]["passed"] is True
        assert record["attempts"][0]["visual_review"]["status"] == "unavailable"
        assert record["models"]["director"]["model"]
    app.state.db.dispose()


@pytest.mark.anyio
async def test_creative_generation_appears_in_poster_and_downloadable_record(app_config: AppConfig, monkeypatch):
    provider = FakeVisualProvider()
    app = create_app(app_config, ProviderRegistry([provider]))
    Base.metadata.create_all(app.state.db.engine)
    with app.state.db.session() as session:
        seed_database(session, app_config)
        asset = session.scalar(select(Asset).where(Asset.type == "robot", Asset.approved.is_(True)))
        template = session.scalar(select(PosterTemplate).where(PosterTemplate.active.is_(True)))
        package = ContentPackage(lesson_id=1)
        session.add(package)
        session.flush()
        concept = VisualConcept(package_id=package.id, version=1, metaphor="A path", motif_prompt="A path",
                                motif_json=None, desired_pose_tags=[], robot_asset_id=asset.id, template_id=template.id,
                                headline="A CLEAR PATH", status="draft")
        session.add(concept)
        session.commit()
        package_id, concept_id = package.id, concept.id
    def render(_self, _source, output: Path, **_kwargs):
        Image.new("RGBA", (960, 206), "#ff2d8d").save(output)
    monkeypatch.setattr(CreativeMotifService, "_render", render)
    provider.outcomes = [BRIEF, {"svg_source": SVG}]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        generated = await client.post(f"/api/v1/content/packages/{package_id}/visual/{concept_id}/motif/generate",
                                      json={"prompt": "Show a clear path", "kind": "creative_svg"})
        assert generated.status_code == 200, generated.text
        motif = generated.json()["visual_concepts"][0]["motif"]
        assert motif["kind"] == "creative_svg"
        base = f"/api/v1/content/packages/{package_id}/visual/{concept_id}/motif/generations/{motif['generation_id']}"
        record = await client.get(base)
        assert record.status_code == 200
        assert record.json()["generated_source"] == SVG
        png = await client.get(base + "/image")
        assert Image.open(BytesIO(png.content)).size == (960, 206)
        bundle = await client.get(base + "/download")
        with zipfile.ZipFile(BytesIO(bundle.content)) as archive:
            assert {"record.json", "candidate-1.svg", "candidate-1.png"} <= set(archive.namelist())
        poster = await client.get(f"/api/v1/content/packages/{package_id}/poster/preview?size=1080x1350")
        assert poster.status_code == 200, poster.text
        assert Image.open(BytesIO(poster.content)).size == (1080, 1350)
    app.state.db.dispose()


@pytest.mark.anyio
async def test_failed_visual_review_preserves_both_candidates(app_config: AppConfig, monkeypatch):
    provider = FakeVisualProvider()
    app = create_app(app_config, ProviderRegistry([provider]))
    Base.metadata.create_all(app.state.db.engine)
    with app.state.db.session() as session:
        seed_database(session, app_config)
        provider.outcomes = [BRIEF, {"svg_source": SVG}, {"svg_source": SVG}]
        def render(_self, _source, output: Path, **_kwargs):
            Image.new("RGBA", (960, 206), "#ff2d8d").save(output)
        reviews = iter([
            {"status": "failed", "prompt_adherence": 2, "issues": ["Missing focal object"], "corrections": ["Make focal object recognisable"]},
            {"status": "passed", "prompt_adherence": 5, "visual_quality": 5, "composition": 5, "readability": 5, "brand_compatibility": 5},
        ])
        async def review(_self, _png, _prompt, _brief, _reviewer, **_kwargs):
            return next(reviews)
        monkeypatch.setattr(CreativeMotifService, "_render", render)
        monkeypatch.setattr(CreativeMotifService, "_review", review)
        motif = await CreativeMotifService(session, app.state.ai_registry, app_config).generate("Show a clear path")
        archive = app_config.data_path / "motif_generations" / motif.generation_id
        record = json.loads((archive / "record.json").read_text())
        assert record["status"] == "passed"
        assert record["selected_attempt"] == 2
        assert [attempt["visual_review"]["status"] for attempt in record["attempts"]] == ["failed", "passed"]
        assert all((archive / f"candidate-{number}.svg").is_file() and (archive / f"candidate-{number}.png").is_file() for number in (1, 2))
    app.state.db.dispose()


@pytest.mark.anyio
async def test_truncated_model_output_becomes_flagged_preview(app_config: AppConfig, monkeypatch):
    provider = FakeVisualProvider()
    app = create_app(app_config, ProviderRegistry([provider]))
    Base.metadata.create_all(app.state.db.engine)
    with app.state.db.session() as session:
        seed_database(session, app_config)
        truncated = SVG.replace("</svg>", '<path d="M 100')
        provider.outcomes = [BRIEF] + [{"svg_source": truncated}] * 3
        def render(_self, source: str, output: Path, **_kwargs):
            validate_svg(source)
            Image.new("RGBA", (960, 206), "#ff2d8d").save(output)
        monkeypatch.setattr(CreativeMotifService, "_render", render)
        motif = await CreativeMotifService(session, app.state.ai_registry, app_config).generate("A glowing toolbox")
        record = json.loads((app_config.data_path / "motif_generations" / motif.generation_id / "record.json").read_text())
        assert motif.review_status == "needs_user_review"
        assert "may omit requested objects" in record["recovery_note"]
        assert len(record["attempts"]) == 3
        assert record["selected_png"].endswith("-recovered.png")
    app.state.db.dispose()


def test_new_backgrounds_reject_text_but_legacy_svg_validation_stays_compatible():
    from app.services.creative_motif_service import validate_background_svg
    source = SVG.replace('</svg>', '<text x="50" y="50">Legacy label</text></svg>')
    assert validate_svg(source) == source
    with pytest.raises(ValueError, match="text-free"):
        validate_background_svg(source)
