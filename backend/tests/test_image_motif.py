import base64
import io
import json
import zipfile
from pathlib import Path

import pytest

pytestmark = pytest.mark.usefixtures("accepted_motif_concept")
from httpx2 import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy import select

from app.ai.registry import ProviderRegistry
from app.config import AppConfig
from app.main import create_app
from app.models import Base, Asset, ContentPackage, PosterTemplate, VisualConcept
from app.services.image_motif_service import ImageMotifService, SIZE
from app.services.seed_service import seed_database
from test_creative_motif import BRIEF
from test_m5_visual import FakeVisualProvider


@pytest.mark.anyio
async def test_auto_image_motif_archives_reproducible_svg_and_poster(app_config: AppConfig, monkeypatch):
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
        concept = VisualConcept(package_id=package.id, version=1, metaphor="A toolbox", motif_prompt="A toolbox",
                                motif_json=None, desired_pose_tags=[], robot_asset_id=asset.id, template_id=template.id,
                                headline="TOOLS UNBLOCK THE TASK", status="draft")
        session.add(concept)
        session.commit()
        package_id, concept_id = package.id, concept.id
    png_stream = io.BytesIO()
    Image.new("RGB", SIZE, "#123456").save(png_stream, format="PNG")
    async def render(_self, _workflow):
        return png_stream.getvalue()
    async def review(_self, _png, _prompt, _reviewer, **_kwargs):
        return {"status": "passed", "essential_objects_present": True, "prompt_adherence": 5,
                "visual_quality": 5, "composition": 5, "readability": 5, "brand_compatibility": 5}
    monkeypatch.setattr(ImageMotifService, "_render_image", render)
    monkeypatch.setattr(ImageMotifService, "_review_image", review)
    provider.outcomes = [BRIEF]
    prompt = "Show a glowing toolbox containing web search, code execution, file access and automation."
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(f"/api/v1/content/packages/{package_id}/visual/{concept_id}/motif/generate", json={"prompt": prompt})
        assert response.status_code == 200, response.text
        motif = response.json()["visual_concepts"][0]["motif"]
        assert motif["kind"] == "creative_image"
        base = f"/api/v1/content/packages/{package_id}/visual/{concept_id}/motif/generations/{motif['generation_id']}"
        record = (await client.get(base)).json()
        assert record["prompt"] == prompt
        assert record["status"] == "passed"
        assert BRIEF["scene"]["description"] in record["attempts"][0]["image_prompt"]
        assert prompt not in record["attempts"][0]["image_prompt"]
        assert record["attempts"][0]["seed"] >= 0
        archive_path = app_config.data_path / "motif_generations" / motif["generation_id"]
        workflow = json.loads((archive_path / record["attempts"][0]["workflow_file"]).read_text())
        assert workflow["57:27"]["inputs"]["text"] == record["attempts"][0]["image_prompt"]
        svg = (archive_path / record["selected_source"]).read_text()
        assert svg.startswith('<svg xmlns="http://www.w3.org/2000/svg"')
        assert base64.b64decode(svg.split("base64,", 1)[1].split('"', 1)[0]) == png_stream.getvalue()
        bundle = await client.get(base + "/download")
        with zipfile.ZipFile(io.BytesIO(bundle.content)) as z:
            assert {"record.json", "candidate-1.png", "candidate-1.svg", "candidate-1-workflow.json"} <= set(z.namelist())
        poster = await client.get(f"/api/v1/content/packages/{package_id}/poster/preview?size=1080x1350")
        assert poster.status_code == 200, poster.text
        assert Image.open(io.BytesIO(poster.content)).size == (1080, 1350)
        export = await client.post(f"/api/v1/content/packages/{package_id}/poster/export", json={"size": "1080x1350"})
        assert export.status_code == 200, export.text
        download = await client.get(export.json()["download_url"])
        assert download.status_code == 200
        assert download.content == poster.content  # same archived composite in both paths

    app.state.db.dispose()

@pytest.mark.anyio
async def test_failed_image_review_creates_revised_candidate_and_preserves_both(app_config: AppConfig, monkeypatch):
    provider = FakeVisualProvider()
    app = create_app(app_config, ProviderRegistry([provider]))
    Base.metadata.create_all(app.state.db.engine)
    with app.state.db.session() as session:
        seed_database(session, app_config)
        provider.outcomes = [BRIEF]
        png_stream = io.BytesIO()
        Image.new("RGB", SIZE, "#123456").save(png_stream, format="PNG")
        async def render(_self, _workflow):
            return png_stream.getvalue()
        reviews = iter([
            {"status": "failed", "prompt_adherence": 2, "visual_quality": 3,
             "issues": ["No toolbox"], "corrections": ["Make the open toolbox unmistakable"]},
            {"status": "passed", "prompt_adherence": 5, "visual_quality": 5,
             "composition": 5, "readability": 5, "brand_compatibility": 5},
        ])
        async def review(_self, _png, _prompt, _reviewer, **_kwargs):
            return next(reviews)
        monkeypatch.setattr(ImageMotifService, "_render_image", render)
        monkeypatch.setattr(ImageMotifService, "_review_image", review)
        motif = await ImageMotifService(session, app.state.ai_registry, app_config).generate("A glowing toolbox with four tools")
        archive = app_config.data_path / "motif_generations" / motif.generation_id
        record = json.loads((archive / "record.json").read_text())
        assert record["status"] == "passed"
        assert record["selected_attempt"] == 2
        assert "Make the open toolbox unmistakable" in record["attempts"][1]["image_prompt"]
        assert [a["visual_review"]["status"] for a in record["attempts"]] == ["failed", "passed"]
        assert all((archive / f"candidate-{n}.svg").is_file() for n in (1, 2))
    app.state.db.dispose()

LABEL = {"id": "guidance", "text": "Guidance", "role": "solution", "x": 0.8, "y": 0.85,
         "align": "center", "emphasis": True, "placement_guidance": "Quiet area beside the guided route"}
PASS = {"status": "passed", "essential_objects_present": True, "prompt_adherence": 5,
        "visual_quality": 5, "composition": 5, "readability": 5, "brand_compatibility": 5}


@pytest.mark.anyio
async def test_labels_only_endpoint_reuses_background_without_comfyui(app_config, monkeypatch):
    from app.services.motif_review_service import MotifReviewService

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
        concept = VisualConcept(package_id=package.id, version=1, metaphor="A comparison", motif_prompt="Compare an unchecked answer with a checked answer",
                                motif_json=None, desired_pose_tags=[], robot_asset_id=asset.id, template_id=template.id,
                                headline="CHECK THE ANSWER", status="draft")
        session.add(concept)
        session.commit()
        package_id, concept_id = package.id, concept.id

    png_stream = io.BytesIO()
    Image.new("RGB", SIZE, "#123456").save(png_stream, format="PNG")
    background_png = png_stream.getvalue()
    provider.outcomes = [{**BRIEF, "labels": [LABEL]}, {"labels": [{**LABEL, "text": "Verified"}]}]
    comfy_calls, remotion_labels = [], []

    async def render_image(_self, _workflow):
        comfy_calls.append("started")
        return background_png

    def render_remotion(_self, _source, output, *, labels=None, canvas=SIZE):
        remotion_labels.append(labels)
        output.write_bytes(background_png)

    async def review(_self, _png, _prompt, _reviewer, **_kwargs):
        return PASS

    monkeypatch.setattr(ImageMotifService, "_render_image", render_image)
    monkeypatch.setattr(ImageMotifService, "_render", render_remotion)
    monkeypatch.setattr(MotifReviewService, "evaluate", review)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        generated = await client.post(
            f"/api/v1/content/packages/{package_id}/visual/{concept_id}/motif/generate",
            json={"operation": "generate", "prompt": "Compare an unchecked answer with a checked answer"})
        assert generated.status_code == 200, generated.text
        first_motif = generated.json()["visual_concepts"][0]["motif"]
        first_record_url = f"/api/v1/content/packages/{package_id}/visual/{concept_id}/motif/generations/{first_motif['generation_id']}"
        first_record = (await client.get(first_record_url)).json()
        original_background = (app_config.data_path / "motif_generations" / first_motif["generation_id"] / first_record["selected_background"]).read_bytes()

        updated = await client.post(
            f"/api/v1/content/packages/{package_id}/visual/{concept_id}/motif/generate",
            json={"operation": "update_labels", "correction": "Remove all labels"})
        assert updated.status_code == 200, updated.text
        second_motif = updated.json()["visual_concepts"][0]["motif"]
        second_record = (await client.get(
            f"/api/v1/content/packages/{package_id}/visual/{concept_id}/motif/generations/{second_motif['generation_id']}"
        )).json()
        second_archive = app_config.data_path / "motif_generations" / second_motif["generation_id"]
        assert second_record["request_mode"] == "labels_only"
        assert second_record["background_source_generation_id"] == first_motif["generation_id"]
        assert second_record["labels"] == []
        assert (second_archive / second_record["selected_background"]).read_bytes() == original_background
        assert len(comfy_calls) == 1
        assert remotion_labels[-1] == []

        added = await client.post(
            f"/api/v1/content/packages/{package_id}/visual/{concept_id}/motif/generate",
            json={"operation": "update_labels", "correction": 'Add label "Verified" on the right'})
        assert added.status_code == 200, added.text
        third_motif = added.json()["visual_concepts"][0]["motif"]
        third_record = (await client.get(
            f"/api/v1/content/packages/{package_id}/visual/{concept_id}/motif/generations/{third_motif['generation_id']}"
        )).json()
        third_archive = app_config.data_path / "motif_generations" / third_motif["generation_id"]
        assert third_record["labels"][0]["text"] == "Verified"
        assert (third_archive / third_record["selected_background"]).read_bytes() == original_background
        assert len(comfy_calls) == 1
        assert remotion_labels[-1][0]["text"] == "Verified"

    app.state.db.dispose()


@pytest.mark.anyio
@pytest.mark.parametrize("prompt,labels", [
    ("A tangled system becomes manageable with guidance", [LABEL]),
    ("A maze with repeated failed routes and a guided exit", [LABEL]),
    ("A toolkit enables the model to complete a blocked task", []),
])
async def test_independent_backgrounds_optional_labels_and_label_only_repair(app_config, monkeypatch, prompt, labels):
    provider = FakeVisualProvider()
    app = create_app(app_config, ProviderRegistry([provider]))
    Base.metadata.create_all(app.state.db.engine)
    with app.state.db.session() as session:
        seed_database(session, app_config)
        provider.outcomes = [{**BRIEF, "labels": labels}]
        if labels:
            provider.outcomes.append({"labels": [{**LABEL, "y": 0.15}]})
        backgrounds, composites, review_layers = [], [], []
        stream = io.BytesIO()
        Image.new("RGB", SIZE, "#123456").save(stream, format="PNG")
        async def render_image(_self, workflow):
            backgrounds.append(workflow)
            return stream.getvalue()
        def render_labels(_self, source, output, **kwargs):
            composites.append(kwargs)
            Image.new("RGB", SIZE, "#ff2d8d").save(output)
        async def review(_self, _png, _prompt, _reviewer, **kwargs):
            review_layers.append(kwargs.get("labels"))
            if kwargs.get("labels") and len(review_layers) == 2:
                return {**PASS, "status": "failed", "failure_layer": "labels",
                        "corrections": ["Move Guidance above the focal connection"]}
            return PASS
        monkeypatch.setattr(ImageMotifService, "_render_image", render_image)
        monkeypatch.setattr(ImageMotifService, "_render", render_labels)
        monkeypatch.setattr(ImageMotifService, "_review_image", review)
        service = ImageMotifService(session, app.state.ai_registry, app_config)
        motif = await service.generate(prompt)
        record = service.archive(motif.generation_id)
        assert record["status"] == "passed"
        assert len(backgrounds) == 1  # label repair never regenerates the background
        assert len(composites) == (2 if labels else 0)
        assert record["labels"] == ([{**LABEL, "y": 0.15}] if labels else [])
        assert record["selected_background"] != record["selected_png"]
        assert service.image_path(motif.generation_id).read_bytes() == (app_config.data_path / "motif_generations" / motif.generation_id / record["selected_png"]).read_bytes()
        image_prompt = record["attempts"][0]["image_prompt"]
        assert "pseudo-typography" in image_prompt and "fake UI copy" in image_prompt
        assert '"text": "Guidance"' not in image_prompt
        assert "organising cube" not in image_prompt and "four visibly separate compartments" not in image_prompt
    app.state.db.dispose()


@pytest.mark.anyio
@pytest.mark.parametrize("fails", [False, True])
async def test_comfyui_always_requests_gpu_offload_after_job(app_config, monkeypatch, fails):
    import httpx
    requests = []
    client_class = httpx.AsyncClient
    def handler(request):
        requests.append(request)
        if request.url.path == "/free":
            assert json.loads(request.content) == {"unload_models": True, "free_memory": True}
            return httpx.Response(200)
        if request.url.path == "/prompt":
            return httpx.Response(200, json={"prompt_id": "test"})
        if request.url.path == "/history/test":
            return httpx.Response(200, json={"test": {"status": {"status_str": "error"}}} if fails else
                                  {"test": {"outputs": {"9": {"images": [{"filename": "test.png"}]}}}})
        if request.url.path == "/view":
            return httpx.Response(200, content=b"image-bytes")
        raise AssertionError(request.url)
    monkeypatch.setattr("app.services.image_motif_service.httpx.AsyncClient",
                        lambda **kwargs: client_class(transport=httpx.MockTransport(handler), **kwargs))
    service = ImageMotifService(None, None, app_config)
    if fails:
        from app.errors import ConflictError
        with pytest.raises(ConflictError):
            await service._render_image({})
    else:
        assert await service._render_image({}) == b"image-bytes"
    assert requests[-1].url.path == "/free"
    assert service._offload_status == {"status": "requested"}


def test_label_schema_rejects_invalid_and_duplicate_coordinates():
    from pydantic import ValidationError
    from app.services.creative_motif_service import CreativeBrief, CreativeMotifService, RequiredLabelPlan
    for labels in [[{**LABEL, "x": 1.1}], [LABEL, LABEL], [{**LABEL, "text": "   "}]]:
        with pytest.raises(ValidationError):
            CreativeBrief.model_validate({**BRIEF, "labels": labels})
    assert CreativeBrief.model_validate(BRIEF).labels == []
    for strategy in ("helpful", "required"):
        with pytest.raises(ValidationError):
            CreativeBrief.model_validate({**BRIEF, "label_strategy": strategy, "labels": []})
    with pytest.raises(ValidationError):
        RequiredLabelPlan.model_validate({"labels": []})
    assert CreativeMotifService._explicit_label_removal("Remove them")
    assert CreativeMotifService._explicit_label_removal("I don't want them")
    assert CreativeMotifService._explicit_label_request("Add labels to both sides")
    assert not CreativeMotifService._explicit_label_request("No labels are needed")
