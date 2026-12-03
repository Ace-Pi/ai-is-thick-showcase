import json
from typing import Any

import httpx

from app.ai.base import (
    AIProvider,
    GenerationResult,
    ProviderConfigurationError,
    ProviderError,
    ProviderHealth,
)


class OpenAICompatibleProvider(AIProvider):
    name = "openai"

    def __init__(self, base_url: str, api_key: str | None) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    async def generate_text(
        self,
        *,
        prompt: str,
        model: str,
        temperature: float,
        token_limit: int,
        timeout_seconds: float,
    ) -> GenerationResult:
        payload = await self._complete(
            prompt=prompt,
            model=model,
            temperature=temperature,
            token_limit=token_limit,
            timeout_seconds=timeout_seconds,
        )
        return self._result(payload, self._content(payload))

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
        payload = await self._complete(
            prompt=prompt,
            model=model,
            temperature=temperature,
            token_limit=token_limit,
            timeout_seconds=timeout_seconds,
            schema=schema,
        )
        try:
            content = json.loads(self._content(payload))
        except json.JSONDecodeError as error:
            raise ProviderError("OpenAI-compatible provider returned invalid JSON") from error
        if not isinstance(content, dict):
            raise ProviderError("OpenAI-compatible structured output was not an object")
        return self._result(payload, content)

    async def health_check(self, timeout_seconds: float = 3) -> ProviderHealth:
        if not self.api_key:
            return ProviderHealth(
                configured=False,
                healthy=False,
                detail="AIT_OPENAI_API_KEY is not configured.",
            )
        try:
            models = await self.list_models(timeout_seconds)
            return ProviderHealth(
                configured=True,
                healthy=True,
                detail="OpenAI-compatible API is reachable.",
                models=models,
            )
        except ProviderError as error:
            return ProviderHealth(
                configured=True,
                healthy=False,
                detail=str(error),
            )

    async def list_models(self, timeout_seconds: float = 5) -> list[str]:
        self._require_key()
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                response = await client.get(
                    f"{self.base_url}/models", headers=self._headers()
                )
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise ProviderError(f"OpenAI-compatible API is unavailable: {error}") from error
        if not isinstance(payload, dict):
            raise ProviderError("OpenAI-compatible model listing returned an invalid response")
        return sorted(
            item["id"]
            for item in payload.get("data", [])
            if isinstance(item, dict) and isinstance(item.get("id"), str)
        )

    async def _complete(
        self,
        *,
        prompt: str,
        model: str,
        temperature: float,
        token_limit: int,
        timeout_seconds: float,
        schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._require_key()
        request: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": token_limit,
        }
        if schema is not None:
            request["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "structured_response", "strict": True, "schema": schema},
            }
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(),
                    json=request,
                )
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise ProviderError(f"OpenAI-compatible generation failed: {error}") from error
        if not isinstance(payload, dict):
            raise ProviderError("OpenAI-compatible provider returned an invalid response")
        return payload

    def _content(self, payload: dict[str, Any]) -> str:
        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise ProviderError("OpenAI-compatible response did not contain message content") from error
        if not isinstance(content, str):
            raise ProviderError("OpenAI-compatible message content was not text")
        return content

    def _result(
        self, payload: dict[str, Any], content: str | dict[str, Any]
    ) -> GenerationResult:
        usage = payload.get("usage", {})
        return GenerationResult(
            content=content,
            input_tokens=_integer_or_none(usage.get("prompt_tokens")),
            output_tokens=_integer_or_none(usage.get("completion_tokens")),
        )

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    def _require_key(self) -> None:
        if not self.api_key:
            raise ProviderConfigurationError("AIT_OPENAI_API_KEY is not configured")


def _integer_or_none(value: Any) -> int | None:
    return value if isinstance(value, int) else None
