from io import BytesIO

import pytest

pytestmark = pytest.mark.usefixtures("accepted_motif_concept")
from httpx2 import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy import func, select

from app.ai.base import AIProvider, GenerationResult, ProviderHealth
from app.ai.registry import ProviderRegistry
from app.models import AICallLog, AIProfile, ContentPackage, ExperienceCaptionVersion, ExperiencePackage, ExperiencePosterVersion
from app.services.seed_service import seed_database
from app.services.experience_content_service import ExperienceContentService
from app.services.creative_motif_service import CreativeMotifService
from test_creative_motif import BRIEF as CREATIVE_BRIEF, SVG as CREATIVE_SVG

CAPTION = {"hook":"I split the storyboard task.","personal_context":"I was building a storyboard.","what_happened":"The timing was inconsistent.","what_changed":"I used section-level calls.","takeaway":"Let code own timing.","body":"I was building a storyboard. I split generation into sections and let code own timing."}
VISUAL = {"metaphor":"A bounded workflow", "headline":"I LET CODE OWN THE TIMING", "subheadline":"Smaller calls", "template_suggestion":"Big Lesson", "desired_pose_tags":["thinking"], "annotations":["bound the task","check the result"], "footer":"Build checkable workflows"}

class FakeProvider(AIProvider):
    name="ollama"
    def __init__(self): self.outcomes=[]; self.prompts=[]
    async def generate_structured(self, **kwargs):
        self.prompts.append(kwargs["prompt"])
        return GenerationResult(content=self.outcomes.pop(0), input_tokens=3, output_tokens=5)
    async def generate_text(self, **kwargs): return GenerationResult(content="unused")
    async def health_check(self, timeout_seconds=3): return ProviderHealth(configured=True, healthy=True, detail="Ready", models=["test"])
    async def list_models(self, timeout_seconds=5): return ["test"]

@pytest.fixture
def studio(test_app, app_config):
    provider=FakeProvider()
    test_app.state.ai_registry=ProviderRegistry([provider])
    test_app.state.config=app_config.model_copy(update={"remotion_enabled":False})
    with test_app.state.db.session() as session:
        seed_database(session, app_config)
        for profile in session.scalars(select(AIProfile)).all(): profile.max_retries=0
        session.commit()
    return test_app, provider

@pytest.mark.anyio
async def test_ai_outline_uses_the_story_and_requires_explicit_save(studio):
    app, provider = studio
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        e=(await client.post("/api/v1/experiences",json={"title":"Storyboard experiment","what_i_tried":"Section-level calls"})).json()
        p=(await client.post(f"/api/v1/experiences/{e['id']}/packages",json={"format":"poster"})).json()
        base=f"/api/v1/experience-packages/{p['id']}"
        await client.patch(base+"/outline",json={"outline":"My existing outline"})
        provider.outcomes=[{"outline":"1. Storyboard context\n2. Section-level calls\n3. What I learned"}]
        suggestion=await client.post(base+"/outline/generate")
        assert suggestion.status_code == 200
        assert "Section-level calls" in provider.prompts[-1]
        assert "Never invent" in provider.prompts[-1]
        assert (await client.get(base)).json()["outline"] == "My existing outline"
        saved=await client.patch(base+"/outline",json=suggestion.json())
        assert saved.json()["outline"] == suggestion.json()["outline"]
        provider.outcomes=[{"outline":""}]
        assert (await client.post(base+"/outline/generate")).status_code == 502
        assert (await client.get(base)).json()["outline"] == suggestion.json()["outline"]

@pytest.mark.anyio
async def test_story_review_is_optional_classified_and_persisted(studio):
    app, provider=studio
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        experience=(await client.post("/api/v1/experiences",json={"title":"My storyboard","what_i_tried":"Original account"})).json()
        base=f"/api/v1/experiences/{experience['id']}"
        provider.outcomes=[{"questions":[{"field":"what_i_tried","question":"What did you compare?","claim_type":"user_recollection"},{"field":"what_fixed_it","question":"What evidence supports the result?","claim_type":"unverified_outcome"}]}]
        review=await client.post(base+"/story-reviews")
        assert review.status_code == 200
        rid=review.json()["id"]
        assert (await client.get(base)).json()["what_i_tried"] == "Original account"
        assert (await client.patch(base+f"/story-reviews/{rid}/questions/0",json={"status":"answered"})).status_code == 422
        answered=await client.patch(base+f"/story-reviews/{rid}/questions/0",json={"status":"answered","answer":"I recall checking sections","claim_type":"inference"})
        assert answered.json()["questions"][0]["claim_type"] == "inference"
        assert (await client.patch(base+f"/story-reviews/{rid}/questions/1",json={"status":"later","answer":"Need a screenshot"})).json()["questions"][1]["answer"] == "Need a screenshot"
        assert (await client.get(base+"/story-reviews")).json()[0]["questions"][0]["answer"] == "I recall checking sections"
        assert (await client.get(base)).json()["what_i_tried"] == "Original account"
        # No answer or completed review is required for creating a package.
        assert (await client.post(base+"/packages",json={"format":"poster"})).status_code == 201

@pytest.mark.anyio
async def test_experience_poster_caption_versions_export_and_approval(studio):
    app, provider=studio
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        e=(await client.post("/api/v1/experiences",json={"title":"My storyboard","what_i_was_trying_to_do":"Build a storyboard","what_went_wrong":"Timing was inconsistent","what_fixed_it":"Section-level calls"})).json()
        p=(await client.post(f"/api/v1/experiences/{e['id']}/packages",json={"format":"poster"})).json()
        base=f"/api/v1/experience-packages/{p['id']}"
        carousel=(await client.post(f"/api/v1/experiences/{e['id']}/packages",json={"format":"carousel"})).json()
        assert carousel["id"] != p["id"]
        assert (await client.post(base+"/approve")).status_code == 409
        assert (await client.post(base+"/posters/generate")).status_code == 409
        await client.patch(base+"/outline",json={"outline":"Problem, section-level fix, takeaway"})
        provider.outcomes=[CAPTION]
        generated=await client.post(base+"/captions/generate")
        assert generated.status_code == 200, generated.text
        caption=generated.json()["captions"][0]
        assert "Section-level calls" in provider.prompts[-1]
        assert caption["source_snapshot"]["what_fixed_it"] == "Section-level calls"
        assert (await client.post(base+"/posters/generate")).status_code == 409
        await client.patch(base+f"/captions/{caption['id']}",json={**CAPTION,"body":"My reviewed caption"})
        await client.post(base+f"/captions/{caption['id']}/approve")
        assert (await client.patch(base+f"/captions/{caption['id']}",json=CAPTION)).status_code == 409
        provider.outcomes=[VISUAL]
        result=await client.post(base+"/posters/generate")
        assert result.status_code == 200, result.text
        poster=result.json()["posters"][0]
        assert (await client.post(base+f"/posters/{poster['id']}/export")).status_code == 409
        edited={**poster["content"],"headline":"MY EDITED POSTER","annotation_layouts":[{"x":12,"y":65,"width":40,"font_size":32},None]}
        assert (await client.patch(base+f"/posters/{poster['id']}",json=edited)).status_code == 200
        provider.outcomes=[{"kind":"agent_flow","title":"SECTION BY SECTION","nodes":[{"id":"agent","label":"Section call","role":"agent"},{"id":"result","label":"Timed storyboard","role":"result"}],"edges":[{"source":"agent","target":"result"}]}]
        motif=await client.post(base+f"/posters/{poster['id']}/motif/generate",json={"prompt":"Show the section-level workflow","kind":"agent_flow"})
        assert motif.status_code == 200
        assert motif.json()["posters"][0]["content"]["motif"]["title"] == "SECTION BY SECTION"
        assert motif.json()["posters"][0]["content"]["annotation_layouts"] == edited["annotation_layouts"]
        preview=await client.get(base+f"/posters/{poster['id']}/preview")
        assert Image.open(BytesIO(preview.content)).size == (1080,1350)
        await client.post(base+f"/posters/{poster['id']}/approve")
        assert (await client.patch(base+f"/posters/{poster['id']}",json=edited)).status_code == 409
        assert (await client.post(base+"/approve")).status_code == 409
        exported=(await client.post(base+f"/posters/{poster['id']}/export")).json()
        image=(await client.get(exported["posters"][0]["export_url"])).content
        assert Image.open(BytesIO(image)).size == (1080,1350)
        assert (await client.post(base+"/approve")).json()["status"] == "approved"
        # Re-export uses the approved file and never invokes AI.
        await client.post(base+f"/posters/{poster['id']}/export")
        assert (await client.get(exported["posters"][0]["export_url"])).content == image
        provider.outcomes=[CAPTION]
        regenerated=(await client.post(base+"/captions/generate")).json()
        assert regenerated["status"] == "drafting"
        assert [x["version"] for x in regenerated["captions"]] == [2,1]
        assert regenerated["captions"][1]["content"]["body"] == "My reviewed caption"
        await client.post(base+f"/captions/{regenerated['captions'][0]['id']}/approve")
        assert (await client.post(base+"/approve")).status_code == 409
        provider.outcomes=[VISUAL]
        new_poster=(await client.post(base+"/posters/generate")).json()
        assert [x["version"] for x in new_poster["posters"]] == [2,1]
        assert new_poster["posters"][1]["status"] == "approved"
        assert new_poster["posters"][1]["content"]["headline"] == "MY EDITED POSTER"
        assert (await client.get(exported["posters"][0]["export_url"])).content == image
        assert (await client.get(f"/api/v1/experience-packages/{carousel['id']}")).json()["captions"] == []
        with app.state.db.session() as session:
            assert session.scalar(select(func.count(ContentPackage.id))) == 0
            assert session.scalar(select(func.count(ExperienceCaptionVersion.id))) == 2
            assert session.scalar(select(func.count(ExperiencePosterVersion.id))) == 2

@pytest.mark.anyio
async def test_failed_generation_does_not_create_a_version_and_cross_package_edits_fail(studio):
    app, provider=studio
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        e=(await client.post("/api/v1/experiences",json={"title":"Partial story"})).json()
        p=(await client.post(f"/api/v1/experiences/{e['id']}/packages",json={"format":"poster"})).json()
        base=f"/api/v1/experience-packages/{p['id']}"
        provider.outcomes=[{"body":"Only a body"}]
        failed=await client.post(base+"/captions/generate")
        assert failed.status_code == 502
        assert (await client.get(base)).json()["captions"] == []
        with app.state.db.session() as session:
            assert session.scalar(select(AICallLog).where(AICallLog.task_type=="experience_writer")).success is False
        provider.outcomes=[CAPTION]
        caption=(await client.post(base+"/captions/generate")).json()["captions"][0]
        p2=(await client.post(f"/api/v1/experiences/{e['id']}/packages",json={"format":"poster"})).json()
        assert (await client.patch(f"/api/v1/experience-packages/{p2['id']}/captions/{caption['id']}",json=CAPTION)).status_code == 404

@pytest.mark.anyio
async def test_export_failure_preserves_version_and_does_not_approve_package(studio, monkeypatch):
    app, provider=studio
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        e=(await client.post("/api/v1/experiences",json={"title":"Storyboard experiment"})).json()
        p=(await client.post(f"/api/v1/experiences/{e['id']}/packages",json={"format":"poster"})).json()
        base=f"/api/v1/experience-packages/{p['id']}"
        provider.outcomes=[CAPTION,VISUAL]
        cap=(await client.post(base+"/captions/generate")).json()["captions"][0]
        await client.post(base+f"/captions/{cap['id']}/approve")
        visual=(await client.post(base+"/posters/generate")).json()["posters"][0]
        await client.post(base+f"/posters/{visual['id']}/approve")
        def fail(*args, **kwargs): raise OSError("Simulated disk failure")
        monkeypatch.setattr(ExperienceContentService,"render",fail)
        response=await client.post(base+f"/posters/{visual['id']}/export")
        assert response.status_code == 409
        assert "export failed" in response.json()["detail"]
        current=(await client.get(base)).json()
        assert current["posters"][0]["status"] == "approved"
        assert current["posters"][0]["export_url"] is None
        assert (await client.post(base+"/approve")).status_code == 409


@pytest.mark.anyio
async def test_experience_auto_motif_uses_creative_renderer_and_keeps_archive(studio, monkeypatch):
    app, provider = studio
    def render(_self, _source, output):
        Image.new("RGBA", (960, 206), "#ff2d8d").save(output)
    monkeypatch.setattr(CreativeMotifService, "_render", render)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        experience = (await client.post("/api/v1/experiences", json={"title": "Tangled outputs"})).json()
        package = (await client.post(f"/api/v1/experiences/{experience['id']}/packages", json={"format": "poster"})).json()
        base = f"/api/v1/experience-packages/{package['id']}"
        provider.outcomes = [CAPTION, VISUAL, CREATIVE_BRIEF, {"svg_source": CREATIVE_SVG}]
        caption = (await client.post(base + "/captions/generate")).json()["captions"][0]
        await client.post(base + f"/captions/{caption['id']}/approve")
        poster = (await client.post(base + "/posters/generate")).json()["posters"][0]
        generated = await client.post(base + f"/posters/{poster['id']}/motif/generate", json={"prompt": "Show tangled outputs becoming a clear route", "kind": "creative_svg"})
        assert generated.status_code == 200, generated.text
        motif = generated.json()["posters"][0]["content"]["motif"]
        assert motif["kind"] == "creative_svg"
        archive = base + f"/posters/{poster['id']}/motif/generations/{motif['generation_id']}"
        record = await client.get(archive)
        assert record.status_code == 200
        assert record.json()["generated_source"] == CREATIVE_SVG
        assert (await client.get(archive + "/download")).status_code == 200
        preview = await client.get(base + f"/posters/{poster['id']}/preview")
        assert Image.open(BytesIO(preview.content)).size == (1080, 1350)
