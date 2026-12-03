from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient
import pytest


@pytest.mark.anyio
async def test_health_reports_database(test_app: FastAPI) -> None:
    async with AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "0.1.0", "database": "ok"}


@pytest.mark.anyio
async def test_settings_validation_uses_problem_details(test_app: FastAPI) -> None:
    async with AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://test"
    ) as client:
        response = await client.put(
            "/api/v1/settings/storage",
            json={"data_path": "", "export_path": ""},
        )
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["title"] == "Request validation failed"


@pytest.mark.anyio
async def test_brand_cannot_enable_automatic_publishing(test_app: FastAPI) -> None:
    unsafe_brand = {
        "series_name": "Test",
        "thesis": "Test thesis",
        "tone": [],
        "avoid": [],
        "must": [],
        "visual": {
            "background": "black",
            "primary_text": "cream",
            "accent": "pink",
            "robot_light": "blue",
            "robot": "robot",
            "annotations": "notes",
        },
        "poster_sizes": ["1080x1350"],
        "human_approval_required": True,
        "automatic_publishing": True,
    }
    async with AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://test"
    ) as client:
        response = await client.put("/api/v1/settings/brand", json=unsafe_brand)
    assert response.status_code == 422
