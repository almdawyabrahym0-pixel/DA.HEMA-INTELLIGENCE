"""FastAPI application entry point.

Phase 0 delivers the foundation only: configuration, structured logging,
request correlation, a consistent error envelope and health probes.
"""

from __future__ import annotations

import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import sessionmaker

from app.api.routes import audit, auth, health, meta
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.request_id import RequestIDMiddleware
from app.db.engine import build_engine

DESCRIPTION = (
    "DA.HEMA Intelligence - Decision Intelligence Operating System. "
    "Phase 0 foundation: health probes, configuration and error handling."
)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description=DESCRIPTION,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    app.state.settings = settings
    app.state.engine = build_engine(settings)
    app.state.session_factory = sessionmaker(
        bind=app.state.engine, expire_on_commit=False
    )

    app.add_middleware(RequestIDMiddleware)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(meta.router, prefix=settings.api_v1_prefix)
    app.include_router(auth.router, prefix=settings.api_v1_prefix)
    app.include_router(audit.router, prefix=settings.api_v1_prefix)

    @app.get("/", tags=["meta"], summary="Service identity")
    def root() -> dict[str, object]:
        return {
            "product": settings.app_name,
            "category": settings.product_category,
            "tagline": settings.tagline,
            "version": settings.version,
            "environment": settings.environment,
            "phase": "0 - foundation",
            "docs": "/docs",
            "openapi": "/openapi.json",
            "health": "/health",
            "api": settings.api_v1_prefix,
        }

    @app.middleware("http")
    async def timing(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Process-Time-Ms"] = f"{(time.perf_counter() - started) * 1000:.1f}"
        return response

    return app


app = create_app()
