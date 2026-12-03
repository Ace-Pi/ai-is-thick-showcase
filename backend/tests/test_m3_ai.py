import asyncio
from collections.abc import Iterator

from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient
from pydantic import ValidationError
import pytest
from sqlalchemy import func, select

from app.ai.base import AIProvider, GenerationResult, ProviderError, ProviderHealth
from app.ai.registry import ProviderRegistry
from app.config import AppConfig
from app.main import create_app
from app.models import AICallLog, AIProfile, Base, Lesson, LessonCandidate
from app.schemas.ai import AngleSet
from app.services.ai_service import AIService
from app.services.seed_service import seed_database


VALID_LESSON = {
    "title": "Check before guessing",
    "summary": "Use a deterministic check before trusting a model claim.",
    "category": "verification",
    "project": "Demo Studio",
    "content_potential": "high",
    "trying_to_do": None,
    "what_went_wrong": "The model guessed.",
    "what_tried": None,
    "what_fixed_it": "Added a file check.",
    "why_fix_worked": "The tool returned system state.",
    "what_learned": "Verify checkable claims.",
    "where_used": "Demo Studio",
    "tags": ["tools", "verification"],
    "evidence_strength": "medium",
}


class FakeProvider(AIProvider):
    name = "ollama"

    def __init__(self, outcomes: list[object] | None = None, delay: float = 0) -> None:
        self.outcomes = outcomes or []
        self.delay = delay
        self.calls = 0

    async def generate_text(self, **_: object) -> GenerationResult:
        return GenerationResult(content="text", input_tokens=2, output_tokens=3)

    async def generate_structured(self, **_: object) -> GenerationResult:
        self.calls += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return GenerationResult(content=outcome, input_tokens=10, output_tokens=20)

    async def health_check(self, timeout_seconds: float = 3) -> ProviderHealth:
        return ProviderHealth(
            configured=True,
            healthy=True,
            detail="Fake provider ready.",
            models=["test-model"],
        )

    async def list_models(self, timeout_seconds: float = 5) -> list[str]:
        return ["test-model"]


@pytest.fixture
def ai_app(app_config: AppConfig) -> Iterator[tuple[FastAPI, FakeProvider]]:
    provider = FakeProvider()
    app = create_app(app_config, ProviderRegistry([provider]))
    Base.metadata.create_all(app.state.db.engine)
    with app.state.db.session() as session:
        seed_database(session, app_config)
    yield app, provider
    app.state.db.dispose()


@pytest.mark.anyio
async def test_extraction_retries_validates_logs_and_only_creates_candidate(
    ai_app: tuple[FastAPI, FakeProvider],
) -> None:
    app, provider = ai_app
    provider.outcomes = [ProviderError("temporary failure"), VALID_LESSON]
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/v1/ai/tasks/lesson-extraction",
            json={"rough_text": "The model guessed; a file tool fixed it."},
        )
    assert response.status_code == 201
    assert response.json()["status"] == "pending"
    assert response.json()["suggested_lesson_json"]["title"] == "Check before guessing"
    assert provider.calls == 2

    with app.state.db.session() as session:
        assert session.scalar(select(func.count(Lesson.id))) == 3
        assert session.scalar(select(func.count(LessonCandidate.id))) == 1
        log = session.scalar(select(AICallLog))
        assert log is not None
        assert log.success is True
        assert log.retry_count == 1
        assert log.input_tokens == 10
        assert log.output_tokens == 20


@pytest.mark.anyio
async def test_malformed_output_is_never_persisted(
    ai_app: tuple[FastAPI, FakeProvider],
) -> None:
    app, provider = ai_app
    provider.outcomes = [{"title": "Missing required fields"}] * 2
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/v1/ai/tasks/lesson-extraction",
            json={"rough_text": "Sensitive rough note that must not appear in logs."},
        )
    assert response.status_code == 502
    assert "schema validation" in response.json()["detail"]
    with app.state.db.session() as session:
        assert session.scalar(select(func.count(LessonCandidate.id))) == 0
        log = session.scalar(select(AICallLog))
        assert log is not None
        assert log.success is False
        assert "Sensitive rough note" not in (log.error or "")


@pytest.mark.anyio
async def test_timeout_is_bounded_and_logged(
    ai_app: tuple[FastAPI, FakeProvider],
) -> None:
    app, provider = ai_app
    provider.outcomes = [VALID_LESSON, VALID_LESSON]
    provider.delay = 0.05
    with app.state.db.session() as session:
        profile = session.get(AIProfile, "lesson_extractor")
        assert profile is not None
        profile.timeout_seconds = 0.01
        profile.max_retries = 1
        session.commit()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/v1/ai/tasks/lesson-extraction", json={"rough_text": "Timeout test"}
        )
    assert response.status_code == 502
    with app.state.db.session() as session:
        log = session.scalar(select(AICallLog))
        assert log is not None
        assert log.retry_count == 1
        assert "timed out" in (log.error or "")


@pytest.mark.anyio
async def test_profiles_and_provider_status_expose_no_secrets(
    ai_app: tuple[FastAPI, FakeProvider],
) -> None:
    app, _ = ai_app
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        providers = await client.get("/api/v1/ai/providers")
        profiles = await client.get("/api/v1/ai/profiles")
        updated = await client.put(
            "/api/v1/ai/profiles/writer",
            json={
                "provider": "ollama",
                "model": "test-model",
                "temperature": 0.6,
                "token_limit": 2000,
                "timeout_seconds": 30,
                "max_retries": 2,
            },
        )
    assert providers.json()[0]["models"] == ["test-model"]
    assert len(profiles.json()) == 9
    assert updated.json()["model"] == "test-model"
    assert "key" not in str(providers.json()).lower()
    assert "key" not in str(profiles.json()).lower()


def test_angle_contract_requires_exactly_three_items() -> None:
    angle = {
        "hook": "Hook",
        "angle": "Angle",
        "core_message": "Core",
        "story_angle": "Story",
        "takeaway": "Takeaway",
    }
    with pytest.raises(ValidationError):
        AngleSet.model_validate({"angles": [angle, angle]})
    assert len(AngleSet.model_validate({"angles": [angle, angle, angle]}).angles) == 3


@pytest.mark.anyio
async def test_text_generation_uses_the_same_profile_and_logging_boundary(
    ai_app: tuple[FastAPI, FakeProvider],
) -> None:
    app, _ = ai_app
    with app.state.db.session() as session:
        result = await AIService(session, app.state.ai_registry).generate_text(
            task_type="writer", prompt="Write from an approved brief."
        )
        log = session.scalar(select(AICallLog))
    assert result == "text"
    assert log is not None
    assert log.task_type == "writer"
    assert log.input_tokens == 2
    assert log.output_tokens == 3
