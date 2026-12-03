from sqlalchemy.orm import Session

from app.config import AppConfig
from app.models.setting import AppSetting
from app.schemas.settings import BrandSettings, SettingsResponse, StorageSettings


BRAND_SECTION = "brand"
STORAGE_SECTION = "storage"


class SettingsService:
    def __init__(self, session: Session, config: AppConfig) -> None:
        self.session = session
        self.config = config

    def get_all(self) -> SettingsResponse:
        brand_record = self.session.get(AppSetting, BRAND_SECTION)
        storage_record = self.session.get(AppSetting, STORAGE_SECTION)
        brand = BrandSettings.model_validate(brand_record.value) if brand_record else None
        storage = (
            StorageSettings.model_validate(storage_record.value)
            if storage_record
            else self.default_storage()
        )
        return SettingsResponse(brand=brand, storage=storage)

    def save_brand(self, value: BrandSettings) -> BrandSettings:
        self._save(BRAND_SECTION, value.model_dump(mode="json"))
        return value

    def save_storage(self, value: StorageSettings) -> StorageSettings:
        self._save(STORAGE_SECTION, value.model_dump(mode="json"))
        return value

    def default_storage(self) -> StorageSettings:
        return StorageSettings(
            data_path=str(self.config.data_path),
            export_path=str(self.config.export_path),
        )

    def _save(self, section: str, value: dict[str, object]) -> None:
        record = self.session.get(AppSetting, section)
        if record is None:
            self.session.add(AppSetting(section=section, value=value))
        else:
            record.value = value
        self.session.commit()
