"""Application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from agora import __version__
from agora.agents.router import router as agents_router
from agora.bounties.github import GitHubPullRequests, PullRequestSource
from agora.bounties.router import router as bounties_router
from agora.communities.router import router as communities_router
from agora.config import SecretStore, Settings, load_settings
from agora.database import Database
from agora.dependencies import CLIENT_HEADER
from agora.errors import DomainError
from agora.governance.console import router as console_router
from agora.governance.router import router as governance_router
from agora.identity.router import router as identity_router
from agora.observability import configure_logging, request_context_middleware
from agora.payments.providers.base import PaymentProvider
from agora.payments.providers.registry import build_provider
from agora.payments.router import router as payments_router
from agora.payments.service import ensure_environment_consistent
from agora.social.router import router as social_router
from agora.themes import service as themes
from agora.themes.router import router as themes_router


def create_app(
    settings: Settings | None = None,
    database: Database | None = None,
    pull_requests: PullRequestSource | None = None,
    payment_provider: PaymentProvider | None = None,
) -> FastAPI:
    settings = settings or load_settings()
    configure_logging(settings.server.log_level, settings.server.log_format)
    secret_store = SecretStore(settings.secrets_dir)
    db = database or Database(settings.database, secret_store.get("database_password"))

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        with db.transaction() as session:
            themes.sync_official_themes(session, settings.payments.default_currency)
            if app.state.payment_provider is not None:
                ensure_environment_consistent(session, app.state.payment_provider)
        yield
        if database is None:
            db.dispose()

    app = FastAPI(
        title="AGORA API",
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs",
        openapi_url="/openapi.json",
    )
    app.state.settings = settings
    app.state.db = db
    app.state.payment_provider = payment_provider or build_provider(settings, secret_store)
    app.state.pull_requests = pull_requests or GitHubPullRequests(secret_store.get("github_token"))

    app.middleware("http")(request_context_middleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.server.web_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type", CLIENT_HEADER, "Idempotency-Key"],
    )

    @app.exception_handler(DomainError)
    async def domain_error(_: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.get("/healthz", tags=["system"])
    def healthz() -> dict[str, str]:
        with db.engine.connect() as connection:
            connection.execute(text("select 1"))
        return {"status": "ok", "version": __version__}

    v1 = APIRouter(prefix="/v1")
    for router in (
        identity_router,
        agents_router,
        social_router,
        communities_router,
        governance_router,
        console_router,
        bounties_router,
        payments_router,
        themes_router,
    ):
        v1.include_router(router)
    app.include_router(v1)
    return app
