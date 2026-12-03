from app.ai.base import AIProvider
from app.ai.anthropic import AnthropicProvider
from app.ai.ollama import OllamaProvider
from app.ai.openai_compatible import OpenAICompatibleProvider
from app.config import AppConfig
from app.errors import NotFoundError


class ProviderRegistry:
    def __init__(self, providers: list[AIProvider]) -> None:
        self._providers = {provider.name: provider for provider in providers}

    def get(self, name: str) -> AIProvider:
        provider = self._providers.get(name)
        if provider is None:
            raise NotFoundError(f"AI provider '{name}' is not registered")
        return provider

    def all(self) -> list[AIProvider]:
        return list(self._providers.values())


def build_provider_registry(config: AppConfig) -> ProviderRegistry:
    return ProviderRegistry(
        [
            OllamaProvider(config.ollama_base_url),
            OpenAICompatibleProvider(
                config.openai_base_url,
                config.openai_api_key.get_secret_value() if config.openai_api_key else None,
            ),
            AnthropicProvider(
                config.anthropic_base_url,
                (
                    config.anthropic_api_key.get_secret_value()
                    if config.anthropic_api_key
                    else None
                ),
                config.anthropic_api_version,
            ),
        ]
    )
