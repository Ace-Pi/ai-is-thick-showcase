from pathlib import Path

from httpx2 import ASGITransport, AsyncClient
import pytest

from app.config import AppConfig
from app.main import create_app
from app.models import Base
from app.services.seed_service import seed_database


@pytest.mark.anyio
async def test_settings_survive_app_restart(app_config: AppConfig) -> None:
    first_app = create_app(app_config)
    Base.metadata.create_all(first_app.state.db.engine)
    with first_app.state.db.session() as session:
        seed_database(session, app_config)

    async with AsyncClient(
        transport=ASGITransport(app=first_app), base_url="http://test"
    ) as client:
        response = await client.put(
            "/api/v1/settings/storage",
            json={"data_path": "/local/data", "export_path": "/local/exports"},
        )
        assert response.status_code == 200

    second_app = create_app(app_config)
    async with AsyncClient(
        transport=ASGITransport(app=second_app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/settings")
        assert response.status_code == 200
        assert response.json()["storage"] == {
            "data_path": "/local/data",
            "export_path": "/local/exports",
        }
