from collections.abc import Iterator
from io import BytesIO
from pathlib import Path

from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient
from PIL import Image
import pytest

from app.ai.base import AIProvider, GenerationResult, ProviderHealth
from app.ai.registry import ProviderRegistry
from app.config import AppConfig, PROJECT_ROOT
from app.main import create_app
from app.models import Base, ContentAngleSet, ContentBriefVersion
from app.services.seed_service import seed_database


MOTIF = {
    "kind": "agent_flow",
    "title": "THE TOOL PATH",
    "caption": "Bound context reaches a real task through a checkable tool path.",
    "nodes": [
        {"id": "context", "label": "Context", "role": "context"},
        {"id": "agent", "label": "Agent", "role": "agent"},
        {"id": "mcp", "label": "MCP", "role": "mcp"},
        {"id": "tool", "label": "Tools", "role": "tool"},
        {"id": "result", "label": "Real task", "role": "result"},
    ],
    "edges": [
        {"source": "context", "target": "agent"},
        {"source": "agent", "target": "mcp"},
        {"source": "mcp", "target": "tool"},
        {"source": "tool", "target": "result"},
    ],
    "accent_node": "mcp",
}


OUT_OF_ORDER_MOTIF = {
    "kind": "agent_flow",
    "title": "LLM / TOOLKIT / RESULT",
    "caption": "The result should be checkable.",
    "nodes": [
        {"id": "result", "label": "Result", "role": "result"},
        {"id": "tools", "label": "MCP + Tools", "role": "tool"},
        {"id": "llm", "label": "LLM", "role": "agent"},
    ],
    "edges": [
        {"source": "result", "target": "llm"},
        {"source": "llm", "target": "tools"},
    ],
    "accent_node": "tools",
}

BEFORE_AFTER_MOTIF = {
    "kind": "before_after",
    "title": "CONTROL THE WORKFLOW",
    "before_label": "CHAOTIC WORKFLOW",
    "after_label": "CONTROLLED WORKFLOW",
    "nodes": [
        {"id": "guess", "label": "Guessing", "role": "before"},
        {"id": "handoff", "label": "Lost handoffs", "role": "before"},
        {"id": "steps", "label": "Clear steps", "role": "after"},
        {"id": "checks", "label": "Checks", "role": "after"},
    ],
    "edges": [
        {"source": "guess", "target": "handoff"},
        {"source": "steps", "target": "checks"},
    ],
    "accent_node": "steps",
}


VISUAL = {
    "metaphor": "A robot trying to carry the whole application in one hand",
    "desired_pose_tags": ["thinking", "core"],
    "template_suggestion": "Big Lesson",
    "headline": "STOP GIVING AI YOUR WHOLE APPLICATION",
    "subheadline": "Small context. Better work.",
    "annotation": "bound the task",
    "motif_prompt": "Show bounded context moving through MCP to a checkable task.",
    "motif": MOTIF,
}


class FakeVisualProvider(AIProvider):
    name = "ollama"

    def __init__(self) -> None:
        self.outcomes: list[object] = []

    async def generate_text(self, **_: object) -> GenerationResult:
        return GenerationResult(content="text")

    async def generate_structured(self, **_: object) -> GenerationResult:
        return GenerationResult(content=self.outcomes.pop(0), input_tokens=4, output_tokens=8)

    async def health_check(self, timeout_seconds: float = 3) -> ProviderHealth:
        return ProviderHealth(configured=True, healthy=True, detail="Ready", models=["test-model"])

    async def list_models(self, timeout_seconds: float = 5) -> list[str]:
        return ["test-model"]


@pytest.fixture
def m5_app(app_config: AppConfig) -> Iterator[tuple[FastAPI, FakeVisualProvider]]:
    # Use a deliberately plain local mark so the preview assertion verifies the
    # renderer stamp without relying on a developer's private brand file.
    wordmark_path = app_config.data_path / "assets" / "wordmark" / "wordmark.png"
    wordmark_path.parent.mkdir(parents=True)
    Image.new("RGBA", (32, 32), "#ff2d8d").save(wordmark_path)
    app_config = app_config.model_copy(update={"wordmark_path": wordmark_path})
    provider = FakeVisualProvider()
    app = create_app(app_config, ProviderRegistry([provider]))
    Base.metadata.create_all(app.state.db.engine)
    with app.state.db.session() as session:
        seed_database(session, app_config)
    yield app, provider
    app.state.db.dispose()


@pytest.mark.anyio
async def test_m5_assets_visual_concepts_and_png_exports(
    m5_app: tuple[FastAPI, FakeVisualProvider],
) -> None:
    app, provider = m5_app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assets = await client.get("/api/v1/assets?type=robot&approved=true")
        templates = await client.get("/api/v1/poster-templates")
        assert assets.status_code == 200
        assert len(assets.json()) == 6
        brand_assets = await client.get("/api/v1/assets?type=poster&category=brand&approved=true")
        assert brand_assets.status_code == 200
        assert [item["key"] for item in brand_assets.json()] == ["ai-is-thick-wordmark"]
        assert templates.status_code == 200
        assert len(templates.json()) == 3

        image = BytesIO()
        Image.new("RGBA", (32, 32), "#57d9ff").save(image, format="PNG")
        upload = await client.post(
            "/api/v1/assets/upload",
            files={"file": ("custom.png", image.getvalue(), "image/png")},
            data={"name": "Custom Bot", "type": "robot", "category": "manual", "tags": "custom,thinking", "metadata_json": "{}"},
        )
        assert upload.status_code == 201, upload.text
        uploaded_asset = upload.json()
        assert uploaded_asset["approved"] is False
        uploaded_image = await client.get(f"/api/v1/assets/{uploaded_asset['id']}/image")
        assert uploaded_image.status_code == 200
        assert uploaded_image.headers["content-type"] == "image/png"
        assert uploaded_image.content == image.getvalue()
        changed = await client.patch(
            f"/api/v1/assets/{uploaded_asset['id']}",
            json={"category": "reactions", "tags": ["custom", "reaction"]},
        )
        assert changed.status_code == 200
        assert changed.json()["category"] == "reactions"
        removed = await client.delete(f"/api/v1/assets/{uploaded_asset['id']}")
        assert removed.status_code == 204

        package = (await client.post("/api/v1/content/packages", json={"series_item_id": 1})).json()
        with app.state.db.session() as session:
            angle_set = ContentAngleSet(
                package_id=package["id"],
                version=1,
                angles=[
                    {"hook": "Bound the task", "angle": "Small context", "core_message": "Bounded context is safer", "story_angle": "The workflow improved", "takeaway": "Pass only what matters"},
                    {"hook": "Verify the result", "angle": "Checks outside the model", "core_message": "Applications should verify", "story_angle": "A check caught drift", "takeaway": "Make claims checkable"},
                    {"hook": "Give it tools", "angle": "Environment design", "core_message": "Tools beat vague context", "story_angle": "The tool made progress visible", "takeaway": "Design the path"},
                ],
                status="approved",
                selected_index=0,
                selected_angle={
                    "hook": "Bound the task",
                    "angle": "Small context",
                    "core_message": "Bounded context is safer",
                    "story_angle": "The workflow improved",
                    "takeaway": "Pass only what matters",
                },
            )
            session.add(angle_set)
            session.flush()
            session.add(
                ContentBriefVersion(
                    package_id=package["id"],
                    angle_set_id=angle_set.id,
                    version=1,
                    content_json={
                        "hook": "Bound the task",
                        "problem": "The context was too broad.",
                        "discovery": "A smaller task was checkable.",
                        "fix": "Pass the smallest useful context.",
                        "rule": "Bound the environment.",
                        "takeaway": "Small context wins.",
                    },
                    status="approved",
                )
            )
            session.commit()

        provider.outcomes = [VISUAL]
        generated = await client.post(f"/api/v1/content/packages/{package['id']}/visual/generate")
        assert generated.status_code == 200, generated.text
        visual_package = generated.json()
        concept = visual_package["visual_concepts"][0]
        assert concept["template"]["name"] == "Big Lesson"
        assert concept["robot_asset"]["key"] == "robot-thinking"
        assert concept["motif"]["accent_node"] == "mcp"
        assert [node["label"] for node in concept["motif"]["nodes"]] == ["Context", "Agent", "MCP", "Tools", "Real task"]

        provider.outcomes = [OUT_OF_ORDER_MOTIF]
        motif_response = await client.post(
            f'/api/v1/content/packages/{package["id"]}/visual/{concept["id"]}/motif/generate',
            json={"prompt": "Show the agent using a tool boundary.", "kind": "agent_flow"},
        )
        assert motif_response.status_code == 200, motif_response.text
        updated_motif = motif_response.json()["visual_concepts"][0]["motif"]
        assert motif_response.json()["visual_concepts"][0]["motif_prompt"] == "Show the agent using a tool boundary."
        assert [node["label"] for node in updated_motif["nodes"]] == ["Result", "MCP + Tools", "LLM"]
        assert [(edge["source"], edge["target"]) for edge in updated_motif["edges"]] == [("result", "llm"), ("llm", "tools")]

        provider.outcomes = [BEFORE_AFTER_MOTIF]
        comparison_response = await client.post(
            f'/api/v1/content/packages/{package["id"]}/visual/{concept["id"]}/motif/generate',
            json={"prompt": "Show chaos on the left and control on the right.", "kind": "before_after"},
        )
        assert comparison_response.status_code == 200, comparison_response.text
        updated_motif = comparison_response.json()["visual_concepts"][0]["motif"]
        assert updated_motif["kind"] == "before_after"
        assert updated_motif["before_label"] == "CHAOTIC WORKFLOW"
        assert updated_motif["after_label"] == "CONTROLLED WORKFLOW"
        assert [node["role"] for node in updated_motif["nodes"]] == ["before", "before", "after", "after"]

        provider.outcomes = [OUT_OF_ORDER_MOTIF, OUT_OF_ORDER_MOTIF]
        fallback_response = await client.post(
            f'/api/v1/content/packages/{package["id"]}/visual/{concept["id"]}/motif/generate',
            json={"prompt": "Show chaotic work on the left and control on the right.", "kind": "before_after"},
        )
        assert fallback_response.status_code == 200, fallback_response.text
        updated_motif = fallback_response.json()["visual_concepts"][0]["motif"]
        assert updated_motif["kind"] == "before_after"
        assert updated_motif["before_label"] == "CHAOTIC WORKFLOW"

        composed = await client.patch(
            f"/api/v1/content/packages/{package['id']}/visual/{concept['id']}",
            json={
                "metaphor": concept["metaphor"],
                "motif_prompt": concept["motif_prompt"],
                "motif": updated_motif,
                "desired_pose_tags": concept["desired_pose_tags"],
                "robot_asset_id": concept["robot_asset_id"],
                "template_id": concept["template_id"],
                "headline": concept["headline"],
                "subheadline": concept["subheadline"],
                "annotation": concept["annotation"],
                "annotations": ["Same brain. Different CPU.", "Give it tools."],
                "footer": "FIELD NOTES / BUILD THE ENVIRONMENT",
                "robot_composition": {
                    "mode": "present",
                    "target": "motif-tools",
                    "side": "right",
                    "flip": True,
                    "scale": 1.1,
                    "rotation": -3,
                    "offset_x": 12,
                    "offset_y": -8,
                },
            },
        )
        assert composed.status_code == 200, composed.text
        assert composed.json()["visual_concepts"][0]["robot_composition"]["target"] == "motif-tools"
        assert composed.json()["visual_concepts"][0]["annotations"] == ["Same brain. Different CPU.", "Give it tools."]
        assert composed.json()["visual_concepts"][0]["footer"] == "FIELD NOTES / BUILD THE ENVIRONMENT"
        point_without_pose = await client.patch(
            f"/api/v1/content/packages/{package['id']}/visual/{concept['id']}",
            json={
                "metaphor": concept["metaphor"],
                "motif_prompt": concept["motif_prompt"],
                "motif": updated_motif,
                "desired_pose_tags": concept["desired_pose_tags"],
                "robot_asset_id": concept["robot_asset_id"],
                "template_id": concept["template_id"],
                "headline": concept["headline"],
                "subheadline": concept["subheadline"],
                "annotation": concept["annotation"],
                "robot_composition": {"mode": "point", "target": "motif-tools"},
            },
        )
        assert point_without_pose.status_code == 409

        preview = await client.get(f"/api/v1/content/packages/{package['id']}/poster/preview?size=1080x1080")
        assert preview.status_code == 200
        assert preview.headers["content-type"] == "image/png"
        assert preview.content.startswith(b"\x89PNG")

        export = await client.post(
            f"/api/v1/content/packages/{package['id']}/poster/export", json={"size": "1080x1350"}
        )
        assert export.status_code == 200, export.text
        export_data = export.json()
        assert Path(export_data["file_path"]).is_file()
        download = await client.get(export_data["download_url"])
        assert download.status_code == 200
        assert download.content.startswith(b"\x89PNG")

        approved = await client.post(
            f"/api/v1/content/packages/{package['id']}/visual/{concept['id']}/approve"
        )
        assert approved.status_code == 200
        locked = await client.patch(
            f"/api/v1/content/packages/{package['id']}/visual/{concept['id']}",
            json={
                "metaphor": "Changed",
                "desired_pose_tags": [],
                "robot_asset_id": concept["robot_asset_id"],
                "template_id": concept["template_id"],
                "headline": "Changed",
                "subheadline": None,
                "annotation": None,
            },
        )
        assert locked.status_code == 409
