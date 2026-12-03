from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.config import PROJECT_ROOT


def test_initial_migration_builds_foundation_schema(tmp_path: Path) -> None:
    database_path = tmp_path / "migrated.db"
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "backend" / "alembic"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path}")

    command.upgrade(config, "head")

    inspector = inspect(create_engine(f"sqlite:///{database_path}"))
    tables = set(inspector.get_table_names())
    assert {
        "alembic_version",
        "ai_call_logs",
        "ai_profiles",
        "app_settings",
        "content_angle_sets",
        "content_brief_versions",
        "content_draft_versions",
        "content_packages",
        "evidence",
        "lesson_candidates",
        "lessons",
        "series",
        "series_items",
        "sources",
        "assets",
        "poster_templates",
        "visual_concepts",
        "poster_exports",
        "publications",
        "experiences",
        "experience_evidence",
        "experience_lesson_links",
        "experience_story_reviews",
        "experience_packages",
        "experience_caption_versions",
        "experience_poster_versions",
        "experience_carousels",
        "experience_carousel_slides",
        "experience_publications",
        "content_schedule_entries",
    } <= tables
    package_columns = {column["name"] for column in inspector.get_columns("content_packages")}
    assert {"approved_at", "published_at"} <= package_columns
    visual_columns = {column["name"] for column in inspector.get_columns("visual_concepts")}
    assert {"motif_prompt", "motif_json", "annotation_layouts_json"} <= visual_columns
    assert {"package_id", "platform", "url", "published_at"} <= {
        column["name"] for column in inspector.get_columns("experience_publications")
    }
    schedule_columns = {column["name"] for column in inspector.get_columns("content_schedule_entries")}
    assert {"track", "content_package_id", "experience_package_id", "planned_date", "status", "notes"} <= schedule_columns
