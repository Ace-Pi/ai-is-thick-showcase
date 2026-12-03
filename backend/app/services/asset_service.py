import re
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import AppConfig
from app.errors import ConflictError, NotFoundError
from app.models.visual import Asset, PosterTemplate, VisualConcept
from app.schemas.visual import AssetCreate, AssetRead, AssetUpdate, PosterTemplateRead, RobotAssetMetadata


class AssetService:
    def __init__(self, session: Session, config: AppConfig) -> None:
        self.session = session
        self.config = config

    def list_assets(
        self,
        *,
        asset_type: str | None = None,
        category: str | None = None,
        tag: str | None = None,
        approved: bool | None = None,
    ) -> list[AssetRead]:
        query = select(Asset).order_by(Asset.category, Asset.name, Asset.id)
        if asset_type is not None:
            query = query.where(Asset.type == asset_type)
        if category is not None:
            query = query.where(Asset.category == category)
        if approved is not None:
            query = query.where(Asset.approved == approved)
        assets = list(self.session.scalars(query).all())
        if tag is not None:
            wanted = tag.casefold()
            assets = [asset for asset in assets if wanted in {item.casefold() for item in asset.tags}]
        return [AssetRead.model_validate(asset) for asset in assets]

    def get_asset(self, asset_id: int) -> AssetRead:
        return AssetRead.model_validate(self._get_asset(asset_id))

    def image_path(self, asset_id: int) -> Path:
        """Resolve an uploaded asset image without exposing arbitrary local paths."""
        asset = self._get_asset(asset_id)
        if not asset.file_path:
            raise NotFoundError(f"Asset {asset_id} has no image file")
        candidate = Path(asset.file_path)
        resolved = candidate.resolve() if candidate.is_absolute() else (self.config.data_path / candidate).resolve()
        data_root = self.config.data_path.resolve()
        if data_root not in resolved.parents or not resolved.is_file():
            raise NotFoundError(f"Asset image for {asset_id} does not exist")
        return resolved

    def create(self, value: AssetCreate) -> AssetRead:
        if value.type == "robot":
            RobotAssetMetadata.model_validate(value.metadata_json)
        key = value.key or self._unique_key(value.name)
        if self.session.scalar(select(Asset).where(Asset.key == key)) is not None:
            raise ConflictError(f"Asset key '{key}' already exists")
        asset = Asset(key=key, **value.model_dump(exclude={"key"}))
        self.session.add(asset)
        self.session.commit()
        return self.get_asset(asset.id)

    def update(self, asset_id: int, value: AssetUpdate) -> AssetRead:
        asset = self._get_asset(asset_id)
        if asset.type == "robot" and value.metadata_json is not None:
            RobotAssetMetadata.model_validate(value.metadata_json)
        for field, field_value in value.model_dump(exclude_unset=True).items():
            setattr(asset, field, field_value)
        self.session.commit()
        return self.get_asset(asset.id)

    def approve(self, asset_id: int) -> AssetRead:
        asset = self._get_asset(asset_id)
        asset.approved = True
        self.session.commit()
        return self.get_asset(asset.id)

    def delete(self, asset_id: int) -> None:
        asset = self._get_asset(asset_id)
        used_count = self.session.scalar(
            select(func.count(VisualConcept.id)).where(VisualConcept.robot_asset_id == asset.id)
        ) or 0
        if used_count:
            raise ConflictError(
                "This asset is used by a visual concept and cannot be deleted. Create a replacement or edit the concept first."
            )
        self.session.delete(asset)
        self.session.commit()

    def list_templates(self, *, active: bool | None = True) -> list[PosterTemplateRead]:
        query = select(PosterTemplate).order_by(PosterTemplate.id)
        if active is not None:
            query = query.where(PosterTemplate.active == active)
        return [PosterTemplateRead.model_validate(item) for item in self.session.scalars(query).all()]

    def get_template(self, template_id: int) -> PosterTemplateRead:
        template = self.session.get(PosterTemplate, template_id)
        if template is None:
            raise NotFoundError(f"Poster template {template_id} does not exist")
        return PosterTemplateRead.model_validate(template)

    def upload(
        self,
        *,
        name: str,
        asset_type: str,
        category: str,
        tags: list[str],
        metadata_json: dict[str, Any],
        filename: str,
        content: bytes,
    ) -> AssetRead:
        if len(content) > 20 * 1024 * 1024:
            raise ConflictError("Asset uploads must be 20 MB or smaller")
        suffix = Path(filename).suffix.lower()
        if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
            raise ConflictError("Asset uploads must be PNG, JPEG, or WebP images")
        try:
            with Image.open(BytesIO(content)) as image:
                image.verify()
        except Exception as error:
            raise ConflictError("The uploaded asset is not a readable image") from error

        key = self._unique_key(name)
        safe_category = _slugify(category)
        relative_path = Path("assets") / asset_type / safe_category / f"{key}{suffix}"
        destination = (self.config.data_path / relative_path).resolve()
        data_root = self.config.data_path.resolve()
        if data_root not in destination.parents:
            raise ConflictError("Asset upload path is outside the configured data directory")
        if asset_type == "robot":
            RobotAssetMetadata.model_validate(metadata_json)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
        asset = Asset(
            key=key,
            name=name,
            type=asset_type,
            category=category,
            file_path=str(relative_path),
            tags=tags,
            approved=False,
            metadata_json=metadata_json,
        )
        self.session.add(asset)
        self.session.commit()
        return self.get_asset(asset.id)

    def _get_asset(self, asset_id: int) -> Asset:
        asset = self.session.get(Asset, asset_id)
        if asset is None:
            raise NotFoundError(f"Asset {asset_id} does not exist")
        return asset

    def _unique_key(self, name: str) -> str:
        base = _slugify(name)
        key = base
        suffix = 2
        while self.session.scalar(select(Asset).where(Asset.key == key)) is not None:
            key = f"{base}-{suffix}"
            suffix += 1
        return key


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    return slug or "asset"
