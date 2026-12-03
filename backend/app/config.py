from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class AppConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AIT_",
        env_file=PROJECT_ROOT / ".env",
        extra="ignore",
    )

    app_name: str = "AI Is Thick As Shit"
    app_version: str = "0.1.0"
    api_prefix: str = "/api/v1"
    database_url: str = f"sqlite:///{PROJECT_ROOT / 'data' / 'ai_is_thick.db'}"
    seed_dir: Path = PROJECT_ROOT / "seed"
    data_path: Path = PROJECT_ROOT / "data"
    export_path: Path = PROJECT_ROOT / "data" / "exports"
    wordmark_path: Path = PROJECT_ROOT / "data" / "assets" / "wordmark" / "wordmark.png"
    remotion_project_path: Path = PROJECT_ROOT / "renderer"
    remotion_enabled: bool = True
    creative_vision_enabled: bool = False
    creative_vision_min_score: int = Field(default=4, ge=1, le=5)
    comfyui_base_url: str = "http://127.0.0.1:8188"
    comfyui_timeout_seconds: int = Field(default=180, ge=20, le=900)
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3045", "http://127.0.0.1:3045"]
    )
    ollama_base_url: str = "http://127.0.0.1:11434"
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: SecretStr | None = None
    anthropic_base_url: str = "https://api.anthropic.com/v1"
    anthropic_api_key: SecretStr | None = None
    anthropic_api_version: str = "2023-06-01"


@lru_cache
def get_config() -> AppConfig:
    return AppConfig()
