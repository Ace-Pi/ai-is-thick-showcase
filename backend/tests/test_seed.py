import json
import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.config import AppConfig
from app.db import Database
from app.models import Base, Lesson, Series, SeriesItem
from app.services.seed_service import SeedValidationError, seed_database


def test_seed_is_complete_and_idempotent(app_config: AppConfig) -> None:
    database = Database(app_config.database_url)
    Base.metadata.create_all(database.engine)

    with database.session() as session:
        first = seed_database(session, app_config)
    with database.session() as session:
        lesson = session.scalar(select(Lesson).order_by(Lesson.id))
        lesson.title = "User-edited demo title"
        session.commit()
    with database.session() as session:
        second = seed_database(session, app_config)
        assert session.scalar(select(Lesson).order_by(Lesson.id)).title == "User-edited demo title"
        assert session.scalar(select(func.count(Lesson.id))) == 3
        assert session.scalar(select(func.count(Series.id))) == 1
        assert session.scalar(select(func.count(SeriesItem.id))) == 3
        assert all(
            item.lesson is not None
            for item in session.scalars(select(SeriesItem)).all()
        )

    assert first.lessons_inserted == 3
    assert first.series_items_inserted == 3
    assert first.settings_inserted == 2
    assert first.ai_profiles_inserted == 9
    assert second.lessons_inserted == 0
    assert second.lessons_skipped == 3
    assert second.series_items_skipped == 3
    assert second.settings_skipped == 2
    assert second.ai_profiles_skipped == 9
    database.dispose()


def test_invalid_cross_reference_writes_nothing(
    app_config: AppConfig, tmp_path: Path
) -> None:
    invalid_seed_dir = tmp_path / "invalid-seed"
    shutil.copytree(app_config.seed_dir, invalid_seed_dir)
    series_path = invalid_seed_dir / "series.json"
    series = json.loads(series_path.read_text(encoding="utf-8"))
    series["items"][0]["lesson_key"] = "does-not-exist"
    series_path.write_text(json.dumps(series), encoding="utf-8")
    invalid_config = app_config.model_copy(update={"seed_dir": invalid_seed_dir})

    database = Database(app_config.database_url)
    Base.metadata.create_all(database.engine)
    with database.session() as session:
        with pytest.raises(SeedValidationError, match="missing lesson keys"):
            seed_database(session, invalid_config)
        assert session.scalar(select(func.count(Lesson.id))) == 0
    database.dispose()
