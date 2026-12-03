import pytest
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.models import (
    Experience,
    ExperienceCaptionVersion,
    ExperienceCarousel,
    ExperienceCarouselSlide,
    ExperiencePackage,
    ExperiencePosterVersion,
)


@pytest.mark.anyio
async def test_delete_removes_only_draft_carousel_package_and_its_exports(test_app, app_config):
    with test_app.state.db.session() as session:
        experience = Experience(key="delete-test", title="Delete test")
        session.add(experience)
        session.flush()
        draft_package = ExperiencePackage(experience_id=experience.id, format="carousel", status="drafting")
        approved_package = ExperiencePackage(experience_id=experience.id, format="carousel", status="approved")
        poster_package = ExperiencePackage(experience_id=experience.id, format="poster", status="drafting")
        session.add_all([draft_package, approved_package, poster_package])
        session.flush()

        caption = ExperienceCaptionVersion(
            package_id=draft_package.id, version=1, content_json={"body": "Draft caption"},
            source_snapshot_json={}, status="draft",
        )
        poster = ExperiencePosterVersion(
            package_id=draft_package.id, version=1, content_json={}, source_snapshot_json={}, status="draft",
        )
        draft_carousel = ExperienceCarousel(
            package_id=draft_package.id, version=1, carousel_type="story", title="Unused draft",
            status="draft", source_snapshot_json={},
        )
        approved_carousel = ExperienceCarousel(
            package_id=approved_package.id, version=1, carousel_type="story", title="Keep this approved carousel",
            status="approved", source_snapshot_json={},
        )
        session.add_all([caption, poster, draft_carousel, approved_carousel])
        session.flush()
        session.add(ExperienceCarouselSlide(carousel_id=draft_carousel.id, position=1, content_json={"headline": "Draft slide"}))
        draft_package.current_caption_version_id = caption.id
        draft_package.current_visual_version_id = draft_carousel.id
        session.commit()
        draft_id = draft_package.id
        approved_id = approved_package.id
        poster_id = poster_package.id
        draft_carousel_id = draft_carousel.id

    export_dir = app_config.export_path / "experiences" / f"package-{draft_id}" / "carousel-v1"
    export_dir.mkdir(parents=True)
    export_file = export_dir / "carousel.pdf"
    export_file.write_bytes(b"draft export")

    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        assert (await client.delete(f"/api/v1/experience-packages/{approved_id}")).status_code == 409
        assert (await client.delete(f"/api/v1/experience-packages/{poster_id}")).status_code == 409
        deleted = await client.delete(f"/api/v1/experience-packages/{draft_id}")
        assert deleted.status_code == 204
        assert (await client.get(f"/api/v1/experience-packages/{draft_id}")).status_code == 404
        assert (await client.delete(f"/api/v1/experience-packages/{draft_id}")).status_code == 404

    assert not export_file.exists()
    with test_app.state.db.session() as session:
        assert session.scalar(select(func.count(ExperiencePackage.id)).where(ExperiencePackage.id == approved_id)) == 1
        assert session.scalar(select(func.count(ExperienceCarousel.id)).where(ExperienceCarousel.id == draft_carousel_id)) == 0
        assert session.scalar(select(func.count(ExperienceCarouselSlide.id))) == 0
        assert session.scalar(select(func.count(ExperienceCaptionVersion.id))) == 0
        assert session.scalar(select(func.count(ExperiencePosterVersion.id))) == 0
