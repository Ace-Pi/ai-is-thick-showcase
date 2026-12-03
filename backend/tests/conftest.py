from pathlib import Path

import pytest
from fastapi import FastAPI

from app.config import AppConfig, PROJECT_ROOT
from app.main import create_app
from app.models import Base


@pytest.fixture
def app_config(tmp_path: Path) -> AppConfig:
    return AppConfig(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        seed_dir=PROJECT_ROOT / "seed",
        data_path=tmp_path / "data",
        export_path=tmp_path / "data" / "exports",
    )


@pytest.fixture
def test_app(app_config: AppConfig) -> FastAPI:
    app = create_app(app_config)
    Base.metadata.create_all(app.state.db.engine)
    return app


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def accepted_motif_concept(monkeypatch):
    """Other motif suites mock this new external check; its real contract has its own suite."""
    from app.services.motif_concept_service import MotifConceptService
    async def check(_self, instruction, scene, labels):
        return {"status": "passed", "inferred_message": "The scene communicates the current lesson",
                "application_violations": [], "issues": [], "corrections": []}
    monkeypatch.setattr(MotifConceptService, "check", check)
