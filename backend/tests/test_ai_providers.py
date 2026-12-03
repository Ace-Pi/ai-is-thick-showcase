from collections.abc import Iterator
from typing import Any

import pytest

from app.ai.anthropic import AnthropicProvider
from app.ai.ollama import OllamaProvider
from app.ai.registry import build_provider_registry
from app.config import AppConfig


class StubResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return self.payload


class StubAsyncClient:
    def __init__(self, responses: Iterator[dict[str, Any]]) -> None:
        self.responses = responses
        self.requests: list[tuple[str, str, dict[str, Any]]] = []

    async def __aenter__(self) -> "StubAsyncClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def get(self, url: str, **kwargs: Any) -> StubResponse:
        self.requests.append(("GET", url, kwargs))
        return StubResponse(next(self.responses))

    async def post(self, url: str, **kwargs: Any) -> StubResponse:
        self.requests.append(("POST", url, kwargs))
        return StubResponse(next(self.responses))


@pytest.mark.anyio
async def test_anthropic_lists_every_model_page(monkeypatch: pytest.MonkeyPatch) -> None:
    responses = iter(
        [
            {
                "data": [{"id": "claude-z"}, {"id": "claude-a"}],
                "has_more": True,
                "last_id": "claude-z",
            },
            {"data": [{"id": "claude-m"}], "has_more": False},
        ]
    )
    client = StubAsyncClient(responses)
    monkeypatch.setattr(
        "app.ai.anthropic.httpx.AsyncClient", lambda **_: client
    )

    provider = AnthropicProvider("https://api.anthropic.test/v1", "secret", "v1")
    assert await provider.list_models() == ["claude-a", "claude-m", "claude-z"]
    assert client.requests[1][2]["params"]["after_id"] == "claude-z"
    assert client.requests[0][2]["headers"]["x-api-key"] == "secret"


@pytest.mark.anyio
async def test_anthropic_normalizes_structured_output_and_usage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses = iter(
        [
            {
                "content": [{"type": "text", "text": '{"answer":"yes"}'}],
                "usage": {"input_tokens": 11, "output_tokens": 4},
            }
        ]
    )
    client = StubAsyncClient(responses)
    monkeypatch.setattr(
        "app.ai.anthropic.httpx.AsyncClient", lambda **_: client
    )

    provider = AnthropicProvider("https://api.anthropic.test/v1", "secret", "v1")
    result = await provider.generate_structured(
        prompt="Answer the question.",
        schema={"type": "object"},
        model="claude-test",
        temperature=0.2,
        token_limit=100,
        timeout_seconds=5,
    )

    assert result.content == {"answer": "yes"}
    assert result.input_tokens == 11
    assert result.output_tokens == 4
    request = client.requests[0]
    assert request[0] == "POST"
    assert request[1].endswith("/messages")
    assert "Return only one valid JSON object" in request[2]["json"]["messages"][0][
        "content"
    ]


@pytest.mark.anyio
async def test_anthropic_without_credentials_is_not_configured() -> None:
    provider = AnthropicProvider("https://api.anthropic.test/v1", None, "v1")
    health = await provider.health_check()
    assert health.configured is False
    assert health.healthy is False
    assert health.models == []


@pytest.mark.anyio
async def test_ollama_sanitizes_length_metadata_and_uses_thinking_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses = iter(
        [
            {
                "response": "",
                "thinking": '{"answer":"from thinking"}',
                "prompt_eval_count": 7,
                "eval_count": 3,
            }
        ]
    )
    client = StubAsyncClient(responses)
    monkeypatch.setattr("app.ai.ollama.httpx.AsyncClient", lambda **_: client)

    provider = OllamaProvider("http://ollama.test")
    result = await provider.generate_structured(
        prompt="Return one answer.",
        schema={
            "type": "object",
            "title": "Answer",
            "properties": {
                "answer": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 100,
                }
            },
            "required": ["answer"],
        },
        model="test-model",
        temperature=0.2,
        token_limit=100,
        timeout_seconds=5,
    )

    assert result.content == {"answer": "from thinking"}
    assert result.input_tokens == 7
    assert result.output_tokens == 3
    sent_schema = client.requests[0][2]["json"]["format"]
    assert "minLength" not in sent_schema["properties"]["answer"]
    assert "maxLength" not in sent_schema["properties"]["answer"]
    assert sent_schema["properties"]["answer"]["type"] == "string"


def test_default_registry_includes_local_and_optional_api_providers() -> None:
    registry = build_provider_registry(
        AppConfig(openai_api_key="openai-secret", anthropic_api_key="anthropic-secret")
    )
    assert [provider.name for provider in registry.all()] == [
        "ollama",
        "openai",
        "anthropic",
    ]
