import json
from typing import Any

import httpx

from app.ai.base import AIProvider, GenerationResult, ProviderError, ProviderHealth


class OllamaProvider(AIProvider):
    name = "ollama"

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    async def generate_text(
        self,
        *,
        prompt: str,
        model: str,
        temperature: float,
        token_limit: int,
        timeout_seconds: float,
    ) -> GenerationResult:
        payload = await self._generate(
            prompt=prompt,
            model=model,
            temperature=temperature,
            token_limit=token_limit,
            timeout_seconds=timeout_seconds,
        )
        return self._result(payload, _response_or_thinking(payload))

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
        payload = await self._generate(
            prompt=prompt,
            model=model,
            temperature=temperature,
            token_limit=token_limit,
            timeout_seconds=timeout_seconds,
            schema=_sanitize_schema(schema),
        )
        content = _response_or_thinking(payload)
        try:
            structured = content if isinstance(content, dict) else json.loads(content)
        except json.JSONDecodeError as error:
            raise ProviderError("Ollama returned invalid JSON") from error
        if not isinstance(structured, dict):
            raise ProviderError("Ollama structured output was not an object")
        return self._result(payload, structured)

    async def health_check(self, timeout_seconds: float = 3) -> ProviderHealth:
        try:
            models = await self.list_models(timeout_seconds)
            return ProviderHealth(
                configured=True,
                healthy=True,
                detail="Ollama is reachable.",
                models=models,
            )
        except ProviderError as error:
            return ProviderHealth(
                configured=True,
                healthy=False,
                detail=str(error),
            )

    async def list_models(self, timeout_seconds: float = 5) -> list[str]:
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise ProviderError(f"Ollama is unavailable: {error}") from error
        if not isinstance(payload, dict):
            raise ProviderError("Ollama model listing returned an invalid response")
        return sorted(
            model["name"]
            for model in payload.get("models", [])
            if isinstance(model, dict) and isinstance(model.get("name"), str)
        )

    async def _generate(
        self,
        *,
        prompt: str,
        model: str,
        temperature: float,
        token_limit: int,
        timeout_seconds: float,
        schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        request: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": token_limit},
        }
        if schema is not None:
            request["format"] = schema
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                response = await client.post(f"{self.base_url}/api/generate", json=request)
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise ProviderError(f"Ollama generation failed: {error}") from error
        if not isinstance(payload, dict):
            raise ProviderError("Ollama returned an invalid response")
        return payload

    def _result(
        self, payload: dict[str, Any], content: str | dict[str, Any]
    ) -> GenerationResult:
        return GenerationResult(
            content=content,
            input_tokens=_integer_or_none(payload.get("prompt_eval_count")),
            output_tokens=_integer_or_none(payload.get("eval_count")),
        )


def _integer_or_none(value: Any) -> int | None:
    return value if isinstance(value, int) else None


def _response_or_thinking(payload: dict[str, Any]) -> str | dict[str, Any]:
    response = payload.get("response")
    if isinstance(response, dict):
        return response
    if isinstance(response, str) and response.strip():
        return response

    thinking = payload.get("thinking")
    if isinstance(thinking, str) and thinking.strip():
        return thinking
    return response if isinstance(response, str) else ""


def _sanitize_schema(value: Any) -> Any:
    """Remove Pydantic length metadata unsupported by Ollama's grammar parser."""
    if isinstance(value, dict):
        return {
            key: _sanitize_schema(item)
            for key, item in value.items()
            if key not in {"minLength", "maxLength"}
        }
    if isinstance(value, list):
        return [_sanitize_schema(item) for item in value]
    return value
