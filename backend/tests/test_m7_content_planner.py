from datetime import date, timedelta

import pytest
from httpx2 import ASGITransport, AsyncClient

from app.models import (
    ContentPackage,
    Experience,
    ExperiencePackage,
    ExperiencePublication,
    Lesson,
    Publication,
)


def seed_planner_data(app):
    with app.state.db.session() as session:
        lesson = Lesson(key="lesson-one", title="General workflow", summary="A lesson", category="engineering")
        experience = Experience(
            key="experience-one",
            title="Storyboard experiment",
            status="active",
            evidence_strength="recorded",
            summary="A checked account",
        )
        session.add_all([lesson, experience])
        session.flush()

        general_ready = ContentPackage(lesson_id=lesson.id, status="ready")
        general_ready_to_publish = ContentPackage(lesson_id=lesson.id, status="ready")
        general_draft = ContentPackage(lesson_id=lesson.id, status="drafting")
        experience_poster = ExperiencePackage(experience_id=experience.id, format="poster", status="ready")
        experience_carousel = ExperiencePackage(experience_id=experience.id, format="carousel", status="ready")
        experience_draft = ExperiencePackage(experience_id=experience.id, format="poster", status="drafting")
        experience_published = ExperiencePackage(experience_id=experience.id, format="carousel", status="published")
        session.add_all([general_ready, general_ready_to_publish, general_draft, experience_poster, experience_carousel, experience_draft, experience_published])
        session.flush()

        session.add_all([
            Publication(package_id=general_ready.id, platform="linkedin", url="https://linkedin.com/posts/general"),
            Publication(package_id=general_ready_to_publish.id, platform="linkedin", url="https://linkedin.com/posts/general-published"),
            ExperiencePublication(package_id=experience_published.id, platform="linkedin", url="https://linkedin.com/posts/experience-old"),
        ])
        session.commit()
        return {
            "lesson_id": lesson.id,
            "experience_id": experience.id,
            "general_ready_id": general_ready.id,
            "general_ready_to_publish_id": general_ready_to_publish.id,
            "general_draft_id": general_draft.id,
            "experience_poster_id": experience_poster.id,
            "experience_carousel_id": experience_carousel.id,
            "experience_draft_id": experience_draft.id,
            "experience_published_id": experience_published.id,
        }


@pytest.mark.anyio
async def test_shared_planner_lifecycle_library_history_and_dashboard(test_app):
    ids = seed_planner_data(test_app)
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        # Package readiness is an explicit gate. A package with only an approval state
        # and no exported current content cannot become Ready.
        with test_app.state.db.session() as session:
            approved_without_export = ExperiencePackage(
                experience_id=ids["experience_id"], format="poster", status="approved"
            )
            session.add(approved_without_export)
            session.commit()
            approved_id = approved_without_export.id
        assert (await client.post(f"/api/v1/experience-packages/{approved_id}/ready")).status_code == 409

        planner = (await client.get("/api/v1/content-planner")).json()
        available = planner["available_packages"]
        assert {(item["track"], item["package_id"]) for item in available} == {
            ("general_lesson", ids["general_ready_id"]),
            ("general_lesson", ids["general_ready_to_publish_id"]),
            ("personal_experience", ids["experience_poster_id"]),
            ("personal_experience", ids["experience_carousel_id"]),
        }
        assert ("general_lesson", ids["general_draft_id"]) not in {
            (item["track"], item["package_id"]) for item in available
        }
        assert ("personal_experience", ids["experience_draft_id"]) not in {
            (item["track"], item["package_id"]) for item in available
        }

        future = date.today() + timedelta(days=4)
        later = date.today() + timedelta(days=9)
        planned_experience = await client.post(
            "/api/v1/content-planner/entries",
            json={
                "track": "personal_experience",
                "package_id": ids["experience_poster_id"],
                "planned_date": future.isoformat(),
                "notes": "Review the final caption",
            },
        )
        assert planned_experience.status_code == 201, planned_experience.text
        entry_id = planned_experience.json()["id"]
        assert planned_experience.json()["title"] == "Storyboard experiment"
        assert planned_experience.json()["format"] == "poster"
        assert (await client.post(
            "/api/v1/content-planner/entries",
            json={"track": "personal_experience", "package_id": ids["experience_poster_id"], "planned_date": later.isoformat()},
        )).status_code == 409
        assert (await client.post(
            "/api/v1/content-planner/entries",
            json={"track": "personal_experience", "package_id": ids["experience_draft_id"], "planned_date": later.isoformat()},
        )).status_code == 409

        updated = await client.patch(
            f"/api/v1/content-planner/entries/{entry_id}",
            json={"planned_date": later.isoformat(), "notes": "Approved for next week"},
        )
        assert updated.status_code == 200
        assert updated.json()["planned_date"] == later.isoformat()
        assert updated.json()["notes"] == "Approved for next week"

        general_entry = await client.post(
            "/api/v1/content-planner/entries",
            json={
                "track": "general_lesson",
                "package_id": ids["general_ready_id"],
                "planned_date": future.isoformat(),
            },
        )
        assert general_entry.status_code == 201
        removable = await client.post(
            "/api/v1/content-planner/entries",
            json={
                "track": "personal_experience",
                "package_id": ids["experience_carousel_id"],
                "planned_date": later.isoformat(),
            },
        )
        assert removable.status_code == 201
        assert (await client.delete(f"/api/v1/content-planner/entries/{removable.json()['id']}")).status_code == 204

        general_to_publish_entry = await client.post(
            "/api/v1/content-planner/entries",
            json={
                "track": "general_lesson",
                "package_id": ids["general_ready_to_publish_id"],
                "planned_date": later.isoformat(),
            },
        )
        assert general_to_publish_entry.status_code == 201
        general_package_url = f"/api/v1/content/packages/{ids['general_ready_to_publish_id']}"
        # Recording the manual link does not mark the package Published by itself.
        assert (await client.get(general_package_url)).json()["status"] == "ready"
        general_published = await client.post(general_package_url + "/publish")
        assert general_published.status_code == 200
        assert general_published.json()["status"] == "published"

        publish_url = f"/api/v1/experience-packages/{ids['experience_poster_id']}"
        assert (await client.post(publish_url + "/publish")).status_code == 409
        recorded = await client.post(
            publish_url + "/publications",
            json={"platform": "linkedin", "url": "https://linkedin.com/posts/experience-new"},
        )
        assert recorded.status_code == 200
        assert recorded.json()["status"] == "ready"  # A URL entry alone never auto-publishes.
        published = await client.post(publish_url + "/publish")
        assert published.status_code == 200
        assert published.json()["status"] == "published"
        assert published.json()["publications"][0]["url"] == "https://linkedin.com/posts/experience-new"
        assert (await client.patch(
            f"/api/v1/content-planner/entries/{entry_id}", json={"planned_date": future.isoformat()}
        )).status_code == 409
        assert (await client.delete(f"/api/v1/content-planner/entries/{entry_id}")).status_code == 409

        library_response = await client.get("/api/v1/experiences/library")
        assert library_response.status_code == 200
        library_item = library_response.json()[0]
        published_summary = next(item for item in library_item["packages"] if item["id"] == ids["experience_poster_id"])
        assert published_summary["status"] == "published"
        assert published_summary["publications"][0]["url"] == "https://linkedin.com/posts/experience-new"

        planner_after = (await client.get("/api/v1/content-planner")).json()
        assert {item["status"] for item in planner_after["entries"]} == {"planned", "published"}
        assert {item["track"] for item in planner_after["entries"]} == {"general_lesson", "personal_experience"}
        assert {item["url"] for item in planner_after["publications"]} == {
            "https://linkedin.com/posts/general",
            "https://linkedin.com/posts/general-published",
            "https://linkedin.com/posts/experience-old",
            "https://linkedin.com/posts/experience-new",
        }

        dashboard = (await client.get("/api/v1/series/dashboard")).json()
        assert dashboard["total_experiences"] == 1
        assert dashboard["experiences_needing_review"] == 0
        assert dashboard["ready_experience_posters"] == 0
        assert dashboard["ready_experience_carousels"] == 1
        assert dashboard["published_experience_packages"] == 2
        assert dashboard["next_planned_post"] == {
            "track": "general_lesson",
            "package_id": ids["general_ready_id"],
            "title": "General workflow",
            "format": "LinkedIn + X",
            "planned_date": future.isoformat(),
        }
