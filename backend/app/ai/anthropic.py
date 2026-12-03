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


class AnthropicProvider(AIProvider):
    name = "anthropic"

    def __init__(self, base_url: str, api_key: str | None, api_version: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.api_version = api_version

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
        structured_prompt = (
            f"{prompt}\n\nReturn only one valid JSON object matching this JSON Schema:\n"
            f"{json.dumps(schema, separators=(',', ':'))}"
        )
        payload = await self._complete(
            prompt=structured_prompt,
            model=model,
            temperature=temperature,
            token_limit=token_limit,
            timeout_seconds=timeout_seconds,
        )
        try:
            content = json.loads(self._content(payload))
        except json.JSONDecodeError as error:
            raise ProviderError("Anthropic returned invalid JSON") from error
        if not isinstance(content, dict):
            raise ProviderError("Anthropic structured output was not an object")
        return self._result(payload, content)

    async def health_check(self, timeout_seconds: float = 3) -> ProviderHealth:
        if not self.api_key:
            return ProviderHealth(
                configured=False,
                healthy=False,
                detail="AIT_ANTHROPIC_API_KEY is not configured.",
            )
        try:
            models = await self.list_models(timeout_seconds)
            return ProviderHealth(
                configured=True,
                healthy=True,
                detail="Anthropic API is reachable.",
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
        models: set[str] = set()
        after_id: str | None = None
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                while True:
                    params: dict[str, str | int] = {"limit": 100}
                    if after_id:
                        params["after_id"] = after_id
                    response = await client.get(
                        f"{self.base_url}/models",
                        headers=self._headers(),
                        params=params,
                    )
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, dict):
                        raise ProviderError(
                            "Anthropic model listing returned an invalid response"
                        )
                    page_models = [
                        item["id"]
                        for item in payload.get("data", [])
                        if isinstance(item, dict) and isinstance(item.get("id"), str)
                    ]
                    models.update(page_models)
                    if not payload.get("has_more"):
                        break
                    next_id = payload.get("last_id")
                    if not isinstance(next_id, str) or not next_id or next_id == after_id:
                        raise ProviderError(
                            "Anthropic model listing pagination was invalid"
                        )
                    after_id = next_id
        except ProviderError:
            raise
        except (httpx.HTTPError, ValueError) as error:
            raise ProviderError(f"Anthropic API is unavailable: {error}") from error
        return sorted(models)

    async def _complete(
        self,
        *,
        prompt: str,
        model: str,
        temperature: float,
        token_limit: int,
        timeout_seconds: float,
    ) -> dict[str, Any]:
        self._require_key()
        request = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": token_limit,
        }
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                response = await client.post(
                    f"{self.base_url}/messages",
                    headers=self._headers(),
                    json=request,
                )
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise ProviderError(f"Anthropic generation failed: {error}") from error
        if not isinstance(payload, dict):
            raise ProviderError("Anthropic returned an invalid response")
        return payload

    def _content(self, payload: dict[str, Any]) -> str:
        blocks = payload.get("content")
        if not isinstance(blocks, list):
            raise ProviderError("Anthropic response did not contain content")
        content = "".join(
            block["text"]
            for block in blocks
            if isinstance(block, dict)
            and block.get("type") == "text"
            and isinstance(block.get("text"), str)
        )
        if not content:
            raise ProviderError("Anthropic response did not contain text")
        return content

    def _result(
        self, payload: dict[str, Any], content: str | dict[str, Any]
    ) -> GenerationResult:
        usage = payload.get("usage", {})
        return GenerationResult(
            content=content,
            input_tokens=_integer_or_none(usage.get("input_tokens")),
            output_tokens=_integer_or_none(usage.get("output_tokens")),
        )

    def _headers(self) -> dict[str, str]:
        return {
            "x-api-key": self.api_key or "",
            "anthropic-version": self.api_version,
            "content-type": "application/json",
        }

    def _require_key(self) -> None:
        if not self.api_key:
            raise ProviderConfigurationError("AIT_ANTHROPIC_API_KEY is not configured")


def _integer_or_none(value: Any) -> int | None:
    return value if isinstance(value, int) else None
