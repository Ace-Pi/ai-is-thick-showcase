from typing import Any

from pydantic import BaseModel


class ProblemDetail(BaseModel):
    type: str = "about:blank"
    title: str
    status: int
    detail: str
    instance: str | None = None
    errors: list[dict[str, Any]] | None = None


class HealthResponse(BaseModel):
    status: str
    version: str
    database: str


class BootstrapStatus(BaseModel):
    lesson_count: int
    series_count: int
    series_item_count: int
    brand_configured: bool
