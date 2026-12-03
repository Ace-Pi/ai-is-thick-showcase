from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api.router import api_router
from app.ai.registry import ProviderRegistry, build_provider_registry
from app.config import AppConfig, get_config
from app.db import Database
from app.errors import DomainError
from app.schemas.common import ProblemDetail


def create_app(
    config: AppConfig | None = None,
    provider_registry: ProviderRegistry | None = None,
) -> FastAPI:
    app_config = config or get_config()
    database = Database(app_config.database_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        database.dispose()

    app = FastAPI(
        title=app_config.app_name,
        version=app_config.app_version,
        lifespan=lifespan,
    )
    app.state.config = app_config
    app.state.db = database
    app.state.ai_registry = provider_registry or build_provider_registry(app_config)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_config.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router, prefix=app_config.api_prefix)

    @app.exception_handler(DomainError)
    async def domain_error_handler(request: Request, error: DomainError) -> JSONResponse:
        problem = ProblemDetail(
            type=error.problem_type,
            title=error.title,
            status=error.status_code,
            detail=str(error),
            instance=str(request.url.path),
        )
        return JSONResponse(
            status_code=error.status_code,
            content=problem.model_dump(mode="json"),
            media_type="application/problem+json",
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, error: RequestValidationError
    ) -> JSONResponse:
        problem = ProblemDetail(
            type="urn:ai-is-thick:validation-error",
            title="Request validation failed",
            status=422,
            detail="One or more request fields are invalid.",
            instance=str(request.url.path),
            errors=[{key: value for key, value in item.items() if key != "ctx"} for item in error.errors()],
        )
        return JSONResponse(
            status_code=422,
            content=problem.model_dump(mode="json"),
            media_type="application/problem+json",
        )

    @app.exception_handler(SQLAlchemyError)
    async def database_error_handler(
        request: Request, _: SQLAlchemyError
    ) -> JSONResponse:
        problem = ProblemDetail(
            type="urn:ai-is-thick:database-error",
            title="Database operation failed",
            status=503,
            detail="The local database could not complete the request.",
            instance=str(request.url.path),
        )
        return JSONResponse(
            status_code=503,
            content=problem.model_dump(mode="json"),
            media_type="application/problem+json",
        )

    return app


app = create_app()
