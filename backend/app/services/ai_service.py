import asyncio
from datetime import datetime
from time import perf_counter
from typing import TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.ai.base import ProviderError
from app.ai.registry import ProviderRegistry
from app.errors import AIExecutionError
from app.models.ai import AICallLog, AIProfile
from app.models.base import utc_now
from app.services.ai_profile_service import AIProfileService


OutputModel = TypeVar("OutputModel", bound=BaseModel)


class AIService:
    def __init__(self, session: Session, registry: ProviderRegistry) -> None:
        self.session = session
        self.registry = registry
        self.last_usage: dict[str, int | None] | None = None

    async def generate_structured(
        self,
        *,
        task_type: str,
        prompt: str,
        output_model: type[OutputModel],
    ) -> OutputModel:
        profile = AIProfileService(self.session, self.registry).get(task_type)
        provider = self.registry.get(profile.provider)
        started_at = utc_now()
        started = perf_counter()
        retries_used = 0
        input_tokens = 0
        output_tokens = 0
        has_input_tokens = False
        has_output_tokens = False
        last_error: Exception | None = None

        for attempt in range(profile.max_retries + 1):
            retries_used = attempt
            try:
                result = await asyncio.wait_for(
                    provider.generate_structured(
                        prompt=prompt,
                        schema=output_model.model_json_schema(),
                        model=profile.model,
                        temperature=profile.temperature,
                        token_limit=profile.token_limit,
                        timeout_seconds=profile.timeout_seconds,
                    ),
                    timeout=profile.timeout_seconds,
                )
                if result.input_tokens is not None:
                    input_tokens += result.input_tokens
                    has_input_tokens = True
                if result.output_tokens is not None:
                    output_tokens += result.output_tokens
                    has_output_tokens = True
                validated = output_model.model_validate(result.content)
                self._log(
                    profile=profile,
                    started_at=started_at,
                    started=started,
                    success=True,
                    retry_count=retries_used,
                    input_tokens=input_tokens if has_input_tokens else None,
                    output_tokens=output_tokens if has_output_tokens else None,
                    error=None,
                )
                self.last_usage = {"input_tokens": input_tokens if has_input_tokens else None, "output_tokens": output_tokens if has_output_tokens else None, "retry_count": retries_used}
                return validated
            except (asyncio.TimeoutError, ProviderError, ValidationError) as error:
                last_error = error

        public_error = self._public_error(last_error)
        self._log(
            profile=profile,
            started_at=started_at,
            started=started,
            success=False,
            retry_count=retries_used,
            input_tokens=input_tokens if has_input_tokens else None,
            output_tokens=output_tokens if has_output_tokens else None,
            error=public_error,
        )
        raise AIExecutionError(
            f"{public_error} Retry, choose another provider/model, or edit manually."
        )

    async def generate_text(self, *, task_type: str, prompt: str) -> str:
        profile = AIProfileService(self.session, self.registry).get(task_type)
        provider = self.registry.get(profile.provider)
        started_at = utc_now()
        started = perf_counter()
        retries_used = 0
        input_tokens = 0
        output_tokens = 0
        has_input_tokens = False
        has_output_tokens = False
        last_error: Exception | None = None

        for attempt in range(profile.max_retries + 1):
            retries_used = attempt
            try:
                result = await asyncio.wait_for(
                    provider.generate_text(
                        prompt=prompt,
                        model=profile.model,
                        temperature=profile.temperature,
                        token_limit=profile.token_limit,
                        timeout_seconds=profile.timeout_seconds,
                    ),
                    timeout=profile.timeout_seconds,
                )
                if result.input_tokens is not None:
                    input_tokens += result.input_tokens
                    has_input_tokens = True
                if result.output_tokens is not None:
                    output_tokens += result.output_tokens
                    has_output_tokens = True
                if not isinstance(result.content, str) or not result.content.strip():
                    raise ProviderError("The AI provider returned empty text")
                self._log(
                    profile=profile,
                    started_at=started_at,
                    started=started,
                    success=True,
                    retry_count=retries_used,
                    input_tokens=input_tokens if has_input_tokens else None,
                    output_tokens=output_tokens if has_output_tokens else None,
                    error=None,
                )
                return result.content
            except (asyncio.TimeoutError, ProviderError) as error:
                last_error = error

        public_error = self._public_error(last_error)
        self._log(
            profile=profile,
            started_at=started_at,
            started=started,
            success=False,
            retry_count=retries_used,
            input_tokens=input_tokens if has_input_tokens else None,
            output_tokens=output_tokens if has_output_tokens else None,
            error=public_error,
        )
        raise AIExecutionError(
            f"{public_error} Retry, choose another provider/model, or edit manually."
        )

    def _log(
        self,
        *,
        profile: AIProfile,
        started_at: datetime,
        started: float,
        success: bool,
        retry_count: int,
        input_tokens: int | None,
        output_tokens: int | None,
        error: str | None,
    ) -> None:
        self.session.add(
            AICallLog(
                task_type=profile.task_type,
                provider=profile.provider,
                model=profile.model,
                started_at=started_at,
                duration_ms=max(0, round((perf_counter() - started) * 1000)),
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                success=success,
                retry_count=retry_count,
                error=error,
            )
        )
        self.session.commit()

    def _public_error(self, error: Exception | None) -> str:
        if isinstance(error, asyncio.TimeoutError):
            return "The AI provider timed out."
        if isinstance(error, ValidationError):
            return "The AI provider returned output that failed schema validation."
        if isinstance(error, ProviderError):
            return str(error)[:1000]
        return "The AI task failed unexpectedly."
