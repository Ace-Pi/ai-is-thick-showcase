from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient
import pytest
from sqlalchemy import func, select

from app.config import AppConfig
from app.models import Lesson
from app.services.seed_service import seed_database


def seed_app(test_app: FastAPI, app_config: AppConfig) -> None:
    with test_app.state.db.session() as session:
        seed_database(session, app_config)


@pytest.mark.anyio
async def test_lesson_crud_filter_archive_and_immutable_key(
    test_app: FastAPI, app_config: AppConfig
) -> None:
    seed_app(test_app, app_config)
    async with AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://test"
    ) as client:
        created = await client.post(
            "/api/v1/lessons",
            json={
                "title": "A duplicated title",
                "summary": "First manually approved lesson.",
                "category": "testing",
            },
        )
        duplicate_title = await client.post(
            "/api/v1/lessons",
            json={
                "title": "A duplicated title",
                "summary": "Second manually approved lesson.",
                "category": "testing",
            },
        )
        assert created.status_code == 201
        assert created.json()["key"] == "a-duplicated-title"
        assert duplicate_title.json()["key"] == "a-duplicated-title-2"

        lesson_id = created.json()["id"]
        changed = await client.patch(
            f"/api/v1/lessons/{lesson_id}",
            json={"summary": "Edited summary", "tags": ["manual"]},
        )
        assert changed.json()["summary"] == "Edited summary"
        assert changed.json()["key"] == "a-duplicated-title"
        immutable = await client.patch(
            f"/api/v1/lessons/{lesson_id}", json={"key": "new-key"}
        )
        assert immutable.status_code == 422

        filtered = await client.get("/api/v1/lessons", params={"q": "Edited"})
        assert filtered.json()["total"] == 1

        archived = await client.post(f"/api/v1/lessons/{lesson_id}/archive")
        assert archived.json()["status"] == "archived"
        default_list = await client.get("/api/v1/lessons", params={"q": "Edited"})
        assert default_list.json()["total"] == 0
        archived_list = await client.get(
            "/api/v1/lessons", params={"q": "Edited", "status": "archived"}
        )
        assert archived_list.json()["total"] == 1
        restored = await client.post(f"/api/v1/lessons/{lesson_id}/restore")
        assert restored.json()["status"] == "unused"


@pytest.mark.anyio
async def test_evidence_source_link_and_delete_protection(
    test_app: FastAPI, app_config: AppConfig
) -> None:
    seed_app(test_app, app_config)
    async with AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://test"
    ) as client:
        source = await client.post(
            "/api/v1/sources",
            json={
                "type": "github",
                "name": "Demo Studio",
                "external_id": "example/demo",
                "metadata_json": {"branch": "main"},
            },
        )
        source_id = source.json()["id"]
        evidence = await client.post(
            "/api/v1/lessons/1/evidence",
            json={
                "type": "github_commit",
                "title": "Bounded tools change",
                "source_id": source_id,
                "commit_sha": "abc123",
            },
        )
        assert evidence.status_code == 201
        detail = await client.get("/api/v1/lessons/1")
        assert detail.json()["evidence"][0]["commit_sha"] == "abc123"

        protected = await client.delete(f"/api/v1/sources/{source_id}")
        assert protected.status_code == 409
        assert "referenced" in protected.json()["detail"]

        evidence_id = evidence.json()["id"]
        assert (
            await client.delete(f"/api/v1/lessons/1/evidence/{evidence_id}")
        ).status_code == 204
        assert (await client.delete(f"/api/v1/sources/{source_id}")).status_code == 204


@pytest.mark.anyio
async def test_candidate_requires_acceptance_and_accept_is_idempotent(
    test_app: FastAPI,
) -> None:
    async with AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://test"
    ) as client:
        candidate = await client.post(
            "/api/v1/lesson-candidates",
            json={"rough_text": "The model guessed a file existed."},
        )
        candidate_id = candidate.json()["id"]
        with test_app.state.db.session() as session:
            assert session.scalar(select(func.count(Lesson.id))) == 0

        payload = {
            "lesson": {
                "title": "Check the file first",
                "summary": "A tool check is safer than a guess.",
                "category": "verification",
            }
        }
        accepted = await client.post(
            f"/api/v1/lesson-candidates/{candidate_id}/accept", json=payload
        )
        repeated = await client.post(
            f"/api/v1/lesson-candidates/{candidate_id}/accept", json=payload
        )
        assert accepted.status_code == 200
        assert repeated.json()["id"] == accepted.json()["id"]
        with test_app.state.db.session() as session:
            assert session.scalar(select(func.count(Lesson.id))) == 1

        dismissed = await client.post(
            "/api/v1/lesson-candidates",
            json={"rough_text": "Not a useful lesson."},
        )
        dismissed_id = dismissed.json()["id"]
        await client.post(f"/api/v1/lesson-candidates/{dismissed_id}/dismiss")
        conflict = await client.post(
            f"/api/v1/lesson-candidates/{dismissed_id}/accept", json=payload
        )
        assert conflict.status_code == 409


@pytest.mark.anyio
async def test_series_reorder_and_status_update_are_persistent(
    test_app: FastAPI, app_config: AppConfig
) -> None:
    seed_app(test_app, app_config)
    async with AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://test"
    ) as client:
        series = (await client.get("/api/v1/series")).json()[0]
        first, second = series["items"][:2]
        moved = await client.post(
            f"/api/v1/series/{series['id']}/items/{second['id']}/move",
            json={"direction": "up"},
        )
        positions = moved.json()["items"][:2]
        assert [item["id"] for item in positions] == [second["id"], first["id"]]
        assert [item["position"] for item in positions] == [1, 2]

        updated = await client.patch(
            f"/api/v1/series/{series['id']}/items/{second['id']}",
            json={"status": "drafting"},
        )
        assert updated.json()["status"] == "drafting"
        dashboard = await client.get("/api/v1/series/dashboard")
        assert dashboard.json()["drafts"] == 1


@pytest.mark.anyio
async def test_lesson_can_support_multiple_series_episodes_and_usage_is_derived(
    test_app: FastAPI, app_config: AppConfig
) -> None:
    seed_app(test_app, app_config)
    async with AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://test"
    ) as client:
        series = (await client.get("/api/v1/series")).json()[0]
        lesson_id = series["items"][0]["lesson"]["id"]

        # The same lesson can support another episode in this series.
        repeated = await client.post(
            f"/api/v1/series/{series['id']}/items",
            json={"lesson_id": lesson_id, "working_title": "A second angle"},
        )
        assert repeated.status_code == 200

        detail = (await client.get(f"/api/v1/lessons/{lesson_id}")).json()
        assert detail["status"] == "used"
        assert detail["series_use_count"] == 2
        assert detail["series_count"] == 1

        used = await client.get("/api/v1/lessons", params={"status": "used"})
        assert lesson_id in {item["id"] for item in used.json()["items"]}
