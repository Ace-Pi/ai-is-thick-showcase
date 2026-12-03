import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import AppConfig
from app.models.ai import AIProfile
from app.models.visual import Asset, PosterTemplate
from app.models.lesson import Lesson
from app.models.series import Series, SeriesItem
from app.models.setting import AppSetting
from app.schemas.seed import LessonSeed, SeriesSeed
from app.schemas.ai import AIProfileSeed
from app.schemas.settings import BrandSettings
from app.schemas.visual import AssetCreate, PosterTemplateSeed
from app.services.settings_service import BRAND_SECTION, STORAGE_SECTION, SettingsService


class SeedValidationError(ValueError):
    pass


@dataclass(frozen=True)
class SeedResult:
    lessons_inserted: int = 0
    lessons_skipped: int = 0
    series_inserted: int = 0
    series_skipped: int = 0
    series_items_inserted: int = 0
    series_items_skipped: int = 0
    settings_inserted: int = 0
    settings_skipped: int = 0
    ai_profiles_inserted: int = 0
    ai_profiles_skipped: int = 0
    assets_inserted: int = 0
    assets_skipped: int = 0
    poster_templates_inserted: int = 0
    poster_templates_skipped: int = 0


@dataclass(frozen=True)
class ValidatedSeeds:
    lessons: list[LessonSeed]
    series: SeriesSeed
    brand: BrandSettings
    ai_profiles: list[AIProfileSeed]
    assets: list[AssetCreate]
    poster_templates: list[PosterTemplateSeed]


def load_and_validate_seeds(seed_dir: Path) -> ValidatedSeeds:
    try:
        lessons_raw = _read_json(seed_dir / "lessons.json")
        series_raw = _read_json(seed_dir / "series.json")
        brand_raw = _read_json(seed_dir / "brand.json")
        ai_profiles_raw = _read_json(seed_dir / "ai_profiles.json")
        assets_raw = _read_json(seed_dir / "assets.json")
        poster_templates_raw = _read_json(seed_dir / "poster_templates.json")
        lessons = TypeAdapter(list[LessonSeed]).validate_python(lessons_raw)
        series = SeriesSeed.model_validate(series_raw)
        brand = BrandSettings.model_validate(brand_raw)
        ai_profiles = TypeAdapter(list[AIProfileSeed]).validate_python(ai_profiles_raw)
        assets = TypeAdapter(list[AssetCreate]).validate_python(assets_raw)
        poster_templates = TypeAdapter(list[PosterTemplateSeed]).validate_python(poster_templates_raw)
    except (OSError, json.JSONDecodeError, ValidationError) as error:
        raise SeedValidationError(f"Seed validation failed: {error}") from error

    lesson_keys = [lesson.key for lesson in lessons]
    if len(lesson_keys) != len(set(lesson_keys)):
        raise SeedValidationError("Lesson seed keys must be unique")

    positions = [item.position for item in series.items]
    if len(positions) != len(set(positions)):
        raise SeedValidationError("Series item positions must be unique")
    if positions and sorted(positions) != list(range(1, len(positions) + 1)):
        raise SeedValidationError("Series item positions must be contiguous from 1")

    item_keys = [item.lesson_key for item in series.items]
    if len(item_keys) != len(set(item_keys)):
        raise SeedValidationError("A lesson may only appear once in a seeded series")
    missing_keys = sorted(set(item_keys) - set(lesson_keys))
    if missing_keys:
        raise SeedValidationError(
            f"Series references missing lesson keys: {', '.join(missing_keys)}"
        )

    task_types = [profile.task_type for profile in ai_profiles]
    if len(task_types) != len(set(task_types)):
        raise SeedValidationError("AI profile task types must be unique")

    asset_keys = [asset.key for asset in assets if asset.key is not None]
    if len(asset_keys) != len(set(asset_keys)):
        raise SeedValidationError("Asset seed keys must be unique")
    template_keys = [template.key for template in poster_templates]
    if len(template_keys) != len(set(template_keys)):
        raise SeedValidationError("Poster template seed keys must be unique")

    return ValidatedSeeds(
        lessons=lessons,
        series=series,
        brand=brand,
        ai_profiles=ai_profiles,
        assets=assets,
        poster_templates=poster_templates,
    )


def seed_database(session: Session, config: AppConfig) -> SeedResult:
    seeds = load_and_validate_seeds(config.seed_dir)
    counts = {
        "lessons_inserted": 0,
        "lessons_skipped": 0,
        "series_inserted": 0,
        "series_skipped": 0,
        "series_items_inserted": 0,
        "series_items_skipped": 0,
        "settings_inserted": 0,
        "settings_skipped": 0,
        "ai_profiles_inserted": 0,
        "ai_profiles_skipped": 0,
        "assets_inserted": 0,
        "assets_skipped": 0,
        "poster_templates_inserted": 0,
        "poster_templates_skipped": 0,
    }

    try:
        existing_lessons = {
            lesson.key: lesson for lesson in session.scalars(select(Lesson)).all()
        }
        for lesson_seed in seeds.lessons:
            if lesson_seed.key in existing_lessons:
                counts["lessons_skipped"] += 1
                continue
            lesson = Lesson(**lesson_seed.model_dump())
            session.add(lesson)
            existing_lessons[lesson.key] = lesson
            counts["lessons_inserted"] += 1
        session.flush()

        series = session.scalar(
            select(Series).where(
                Series.name == seeds.series.name,
                Series.season == seeds.series.season,
            )
        )
        if series is None:
            series = Series(
                name=seeds.series.name,
                season=seeds.series.season,
                status=seeds.series.status,
                description=seeds.series.description,
            )
            session.add(series)
            session.flush()
            counts["series_inserted"] += 1
        else:
            counts["series_skipped"] += 1

        existing_items = {
            item.lesson_id: item
            for item in session.scalars(
                select(SeriesItem).where(SeriesItem.series_id == series.id)
            ).all()
        }
        for item_seed in seeds.series.items:
            lesson = existing_lessons[item_seed.lesson_key]
            if lesson.id in existing_items:
                counts["series_items_skipped"] += 1
                continue
            position_conflict = next(
                (
                    item
                    for item in existing_items.values()
                    if item.position == item_seed.position
                ),
                None,
            )
            if position_conflict:
                raise SeedValidationError(
                    f"Series position {item_seed.position} already belongs to another lesson"
                )
            item = SeriesItem(
                series_id=series.id,
                lesson_id=lesson.id,
                position=item_seed.position,
                working_title=item_seed.working_title,
                status=item_seed.status,
            )
            session.add(item)
            existing_items[lesson.id] = item
            counts["series_items_inserted"] += 1

        settings_service = SettingsService(session, config)
        settings_values = {
            BRAND_SECTION: seeds.brand.model_dump(mode="json"),
            STORAGE_SECTION: settings_service.default_storage().model_dump(mode="json"),
        }
        for section, value in settings_values.items():
            if session.get(AppSetting, section) is not None:
                counts["settings_skipped"] += 1
                continue
            session.add(AppSetting(section=section, value=value))
            counts["settings_inserted"] += 1

        for profile_seed in seeds.ai_profiles:
            if session.get(AIProfile, profile_seed.task_type) is not None:
                counts["ai_profiles_skipped"] += 1
                continue
            session.add(AIProfile(**profile_seed.model_dump()))
            counts["ai_profiles_inserted"] += 1

        existing_assets = {
            asset.key: asset for asset in session.scalars(select(Asset)).all()
        }
        for asset_seed in seeds.assets:
            key = asset_seed.key or _slugify(asset_seed.name)
            if key in existing_assets:
                counts["assets_skipped"] += 1
                continue
            asset = Asset(key=key, **asset_seed.model_dump(exclude={"key"}))
            session.add(asset)
            existing_assets[key] = asset
            counts["assets_inserted"] += 1

        existing_templates = {
            template.key: template
            for template in session.scalars(select(PosterTemplate)).all()
        }
        for template_seed in seeds.poster_templates:
            if template_seed.key in existing_templates:
                counts["poster_templates_skipped"] += 1
                continue
            template = PosterTemplate(**template_seed.model_dump())
            session.add(template)
            existing_templates[template.key] = template
            counts["poster_templates_inserted"] += 1

        session.commit()
    except Exception:
        session.rollback()
        raise

    return SeedResult(**counts)


def _read_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def _slugify(value: str) -> str:
    import re

    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "asset"
