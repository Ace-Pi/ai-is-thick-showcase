from io import BytesIO

import pytest
from httpx2 import ASGITransport, AsyncClient
from PIL import Image, ImageDraw
from sqlalchemy import select

from app.ai.registry import ProviderRegistry
from app.main import create_app
from app.models import Asset, Base, ContentPackage, PosterTemplate, VisualConcept
from app.services.poster_service import PosterService
from app.services.seed_service import seed_database
from test_m5_visual import FakeVisualProvider


@pytest.mark.anyio
async def test_annotation_positions_survive_save_reload_and_duplicate(app_config):
    app = create_app(app_config, ProviderRegistry([FakeVisualProvider()]))
    Base.metadata.create_all(app.state.db.engine)
    with app.state.db.session() as session:
        seed_database(session, app_config)
        asset = session.scalar(select(Asset).where(Asset.type == "robot", Asset.approved.is_(True)))
        template = session.scalar(select(PosterTemplate).where(PosterTemplate.active.is_(True)))
        package = ContentPackage(lesson_id=1)
        session.add(package)
        session.flush()
        concept = VisualConcept(package_id=package.id, version=1, metaphor="Guided tasks", headline="GIVE AI A BIBLE",
                                desired_pose_tags=[], robot_asset_id=asset.id, template_id=template.id, status="draft")
        session.add(concept)
        session.commit()
        package_id, concept_id = package.id, concept.id
        payload = {"metaphor": concept.metaphor, "headline": concept.headline,
                   "robot_asset_id": asset.id, "template_id": template.id,
                   "annotations": ["", "A clear source improves the result"],
                   "annotation_layouts": [None, {"x": 52, "y": 83, "width": 38, "font_size": 32}]}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        base = f"/api/v1/content/packages/{package_id}/visual/{concept_id}"
        saved = await client.patch(base, json=payload)
        assert saved.status_code == 200, saved.text
        concept = saved.json()["visual_concepts"][0]
        assert concept["annotations"] == payload["annotations"]
        assert concept["annotation_layouts"] == payload["annotation_layouts"]
        duplicate = await client.post(base + "/duplicate")
        assert duplicate.status_code == 200, duplicate.text
        assert duplicate.json()["visual_concepts"][-1]["annotation_layouts"] == payload["annotation_layouts"]
        preview = await client.get(f"/api/v1/content/packages/{package_id}/poster/preview?size=1080x1350")
        assert preview.status_code == 200, preview.text
        assert Image.open(BytesIO(preview.content)).size == (1080, 1350)
        invalid = await client.patch(base, json={**payload, "annotation_layouts": [{"x": -10}]})
        assert invalid.status_code == 422
        reset = await client.patch(base, json={**payload, "annotation_layouts": [None, None]})
        assert reset.json()["visual_concepts"][0]["annotation_layouts"] == [None, None]
        await client.post(base + "/approve")
        assert (await client.patch(base, json=payload)).status_code == 409
    app.state.db.dispose()


@pytest.mark.parametrize("height", [1080, 1350])
def test_second_annotation_renders_at_its_saved_position_with_first_empty(app_config, height):
    image = Image.new("RGB", (1080, height), "black")
    concept = VisualConcept(annotations_json=["", "Clear guidance"],
                            annotation_layouts_json=[None, {"x": 55, "y": 20, "width": 35, "font_size": 32}])
    asset = Asset(key="robot", name="Robot", metadata_json={})
    PosterService(app_config)._draw_annotation_slots(
        ImageDraw.Draw(image), concept, asset,
        {"annotation-1": (10, 700, 400, 800), "annotation-2": (10, 800, 400, 900)},
        "#ff2d8d", 1080, height,
    )
    bounds = image.getbbox()
    assert bounds is not None
    assert 590 <= bounds[0] <= 610
    assert round(height * .2) <= bounds[1] < round(height * .2) + 50
    assert bounds[2] <= 1080 * .9
