from collections.abc import Iterator

from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient
import pytest

from app.ai.base import AIProvider, GenerationResult, ProviderHealth
from app.ai.registry import ProviderRegistry
from app.config import AppConfig
from app.main import create_app
from app.models import Base
from app.services.seed_service import seed_database


ANGLES = {
    "angles": [
        {
            "hook": "The model was not the bottleneck",
            "angle": "Environment design beats prompt optimism",
            "core_message": "Bounded tools make AI work more reliable",
            "story_angle": "A small verification loop changed the result",
            "takeaway": "Give the model a checkable path to the answer",
        },
        {
            "hook": "Stop asking AI to remember your whole system",
            "angle": "Context boundaries are an engineering control",
            "core_message": "Narrow context produces more useful output",
            "story_angle": "The workflow improved when the task got smaller",
            "takeaway": "Pass the smallest useful context",
        },
        {
            "hook": "A confident answer is not evidence",
            "angle": "Verification belongs outside the model",
            "core_message": "The application should own checkable claims",
            "story_angle": "A deterministic check caught a plausible mistake",
            "takeaway": "Make the system prove what can be checked",
        },
    ]
}

BRIEF = {
    "hook": "A confident answer is not evidence",
    "problem": "The model produced a plausible answer without a reliable check.",
    "discovery": "A narrow deterministic tool made the missing fact observable.",
    "fix": "Move verification into the application workflow and return the result to the model.",
    "rule": "Let the model reason; let the system verify.",
    "takeaway": "Good AI systems engineer the environment around the model.",
}


class FakeContentProvider(AIProvider):
    name = "ollama"

    def __init__(self) -> None:
        self.outcomes: list[object] = []

    async def generate_text(self, **_: object) -> GenerationResult:
        return GenerationResult(content="text")

    async def generate_structured(self, **_: object) -> GenerationResult:
        outcome = self.outcomes.pop(0)
        return GenerationResult(content=outcome, input_tokens=10, output_tokens=20)

    async def health_check(self, timeout_seconds: float = 3) -> ProviderHealth:
        return ProviderHealth(
            configured=True, healthy=True, detail="Fake provider ready.", models=["test-model"]
        )

    async def list_models(self, timeout_seconds: float = 5) -> list[str]:
        return ["test-model"]


@pytest.fixture
def m4_app(app_config: AppConfig) -> Iterator[tuple[FastAPI, FakeContentProvider]]:
    provider = FakeContentProvider()
    app = create_app(app_config, ProviderRegistry([provider]))
    Base.metadata.create_all(app.state.db.engine)
    with app.state.db.session() as session:
        seed_database(session, app_config)
    yield app, provider
    app.state.db.dispose()


@pytest.mark.anyio
async def test_content_workflow_approves_and_preserves_versions(
    m4_app: tuple[FastAPI, FakeContentProvider],
) -> None:
    app, provider = m4_app
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        package_response = await client.post(
            "/api/v1/content/packages", json={"series_item_id": 1}
        )
        package = package_response.json()
        assert package_response.status_code == 201

        provider.outcomes = [ANGLES]
        package = (
            await client.post(
                f"/api/v1/content/packages/{package['id']}/angles/generate"
            )
        ).json()
        angle_set = package["angle_sets"][0]
        assert len(angle_set["angles"]) == 3

        selected = await client.patch(
            f"/api/v1/content/packages/{package['id']}/angles/{angle_set['id']}",
            json={
                "selected_index": 1,
                "edited_angle": {**ANGLES["angles"][1], "takeaway": "Edit before approval"},
            },
        )
        assert selected.status_code == 200
        approved = await client.post(
            f"/api/v1/content/packages/{package['id']}/angles/{angle_set['id']}/approve"
        )
        assert approved.status_code == 200

        provider.outcomes = [BRIEF]
        package = (
            await client.post(
                f"/api/v1/content/packages/{package['id']}/briefs/generate"
            )
        ).json()
        brief = package["brief_versions"][0]
        package = (
            await client.post(
                f"/api/v1/content/packages/{package['id']}/briefs/{brief['id']}/approve"
            )
        ).json()

        provider.outcomes = [
            {"platform": "linkedin", "title": "LinkedIn draft", "body": "LinkedIn copy"},
            {"platform": "x", "title": None, "body": "X copy"},
        ]
        package = (
            await client.post(
                f"/api/v1/content/packages/{package['id']}/drafts/generate",
                json={},
            )
        ).json()
        for draft in package["draft_versions"]:
            package = (
                await client.post(
                    f"/api/v1/content/packages/{package['id']}/drafts/{draft['id']}/approve"
                )
            ).json()
        assert package["status"] == "drafting"
        assert {draft["status"] for draft in package["draft_versions"]} == {"approved"}

        provider.outcomes = [
            {
                **BRIEF,
                "takeaway": "A regenerated brief is a new reviewable version.",
            }
        ]
        package = (
            await client.post(
                f"/api/v1/content/packages/{package['id']}/briefs/generate"
            )
        ).json()
        assert [brief["status"] for brief in package["brief_versions"]] == [
            "approved",
            "draft",
        ]
        immutable = await client.patch(
            f"/api/v1/content/packages/{package['id']}/briefs/{brief['id']}",
            json=BRIEF,
        )
        assert immutable.status_code == 409


@pytest.mark.anyio
async def test_content_approval_boundaries_and_exact_three_validation(
    m4_app: tuple[FastAPI, FakeContentProvider],
) -> None:
    app, provider = m4_app
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        package = (
            await client.post(
                "/api/v1/content/packages", json={"series_item_id": 2}
            )
        ).json()
        package_id = package["id"]
        assert (
            await client.post(f"/api/v1/content/packages/{package_id}/briefs/generate")
        ).status_code == 409
        assert (
            await client.post(f"/api/v1/content/packages/{package_id}/drafts/generate", json={})
        ).status_code == 409

        provider.outcomes = [{"angles": ANGLES["angles"][:2]}] * 2
        malformed = await client.post(
            f"/api/v1/content/packages/{package_id}/angles/generate"
        )
        assert malformed.status_code == 502
        assert "schema validation" in malformed.json()["detail"]
        assert malformed.json()["detail"].count("Sensitive") == 0

        provider.outcomes = [ANGLES]
        package = (
            await client.post(
                f"/api/v1/content/packages/{package_id}/angles/generate"
            )
        ).json()
        angle_set = package["angle_sets"][0]
        assert (
            await client.post(
                f"/api/v1/content/packages/{package_id}/angles/{angle_set['id']}/approve"
            )
        ).status_code == 409
