from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class ProviderError(RuntimeError):
    pass


class ProviderConfigurationError(ProviderError):
    pass


@dataclass(frozen=True)
class GenerationResult:
    content: str | dict[str, Any]
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class ProviderHealth:
    configured: bool
    healthy: bool
    detail: str
    models: list[str] = field(default_factory=list)


class AIProvider(ABC):
    name: str

    @abstractmethod
    async def generate_text(
        self,
        *,
        prompt: str,
        model: str,
        temperature: float,
        token_limit: int,
        timeout_seconds: float,
    ) -> GenerationResult:
        raise NotImplementedError
    @abstractmethod
    async def generate_structured(
        self,
        *,
        prompt: str,
        schema: dict[str, Any],
        model: str,
        temperature: float,
        token_limit: int,
        timeout_seconds: float,
    ) -> GenerationResult:
        raise NotImplementedError

    @abstractmethod
    async def health_check(self, timeout_seconds: float = 3) -> ProviderHealth:
        raise NotImplementedError

    @abstractmethod
    async def list_models(self, timeout_seconds: float = 5) -> list[str]:
        raise NotImplementedError
