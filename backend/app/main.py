"""FastAPI application entry point.

Phase 0 delivers the foundation only: configuration, structured logging,
request correlation, a consistent error envelope and health probes.
"""

from __future__ import annotations

import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import sessionmaker

from app.api.routes import (
    alerts,
    analytics,
    api_keys,
    audit,
    auth,
    data,
    decisions,
    delivery,
    health,
    invitations,
    members,
    meta,
    notifications,
    optimization,
    orders,
    preferences,
    reports,
    setup,
    webhooks,
)
from app.core.config import Settings, get_settings
from app.web.shell import render as render_page
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.request_id import RequestIDMiddleware
from app.db.engine import build_engine

WEB_DIR = Path(__file__).resolve().parent / "web"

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
    from app.core.runtime import prepare

    settings = prepare(settings)
    app.state.settings = settings
    app.state.engine = build_engine(settings)
    app.state.session_factory = sessionmaker(
        bind=app.state.engine, expire_on_commit=False
    )

    # Scheduled synchronisation runs in one background thread. It is off in
    # tests, where a thread would race the test's own database, and can be
    # turned off in any deployment with DAHEMA_SYNC_WORKER_ENABLED=false.
    if settings.sync_worker_enabled and settings.environment != "test":
        from app.core import worker as sync_worker

        sync_worker.start(app.state.session_factory, settings.sync_worker_interval_seconds)

        @app.on_event("shutdown")
        def _stop_sync_worker() -> None:
            sync_worker.stop()

    from app.core.headers import SecurityHeadersMiddleware

    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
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
    app.include_router(data.router, prefix=settings.api_v1_prefix)
    app.include_router(reports.router, prefix=settings.api_v1_prefix)
    app.include_router(invitations.router, prefix=settings.api_v1_prefix)
    app.include_router(optimization.router, prefix=settings.api_v1_prefix)
    app.include_router(decisions.router, prefix=settings.api_v1_prefix)
    app.include_router(notifications.router, prefix=settings.api_v1_prefix)
    app.include_router(orders.router, prefix=settings.api_v1_prefix)
    app.include_router(setup.router, prefix=settings.api_v1_prefix)
    app.include_router(preferences.router, prefix=settings.api_v1_prefix)
    app.include_router(analytics.router, prefix=settings.api_v1_prefix)
    app.include_router(alerts.router, prefix=settings.api_v1_prefix)
    app.include_router(members.router, prefix=settings.api_v1_prefix)
    app.include_router(api_keys.router, prefix=settings.api_v1_prefix)
    app.include_router(webhooks.router, prefix=settings.api_v1_prefix)
    app.include_router(delivery.router, prefix=settings.api_v1_prefix)

    # Refuse to start if a file-upload route exists without python-multipart,
    # with a message that names the fix instead of a bare import error.
    from app.core.form_check import require_multipart

    require_multipart(app)

    from app.core.runtime import assert_schema_present

    assert_schema_present(app.state.engine, settings)

    app.mount("/assets", StaticFiles(directory=WEB_DIR / "assets"), name="assets")

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def site() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/signup", response_class=HTMLResponse, include_in_schema=False)
    def signup_page() -> FileResponse:
        return FileResponse(WEB_DIR / "signup.html")

    @app.get("/reset", response_class=HTMLResponse, include_in_schema=False)
    def reset_page() -> FileResponse:
        return FileResponse(WEB_DIR / "reset.html")

    @app.get("/login", response_class=HTMLResponse, include_in_schema=False)
    def login_page() -> FileResponse:
        return FileResponse(WEB_DIR / "login.html")

    @app.get("/app", response_class=HTMLResponse, include_in_schema=False)
    def app_page() -> HTMLResponse:
        return render_page("app.html", "overview")

    @app.get("/executive", response_class=HTMLResponse, include_in_schema=False)
    def executive_page() -> HTMLResponse:
        return render_page("executive.html", "executive")

    @app.get("/invite/{token}", include_in_schema=False)
    def invite_page(token: str) -> FileResponse:
        return FileResponse(WEB_DIR / "invite.html")

    @app.get("/settings", include_in_schema=False)
    def settings_page() -> HTMLResponse:
        return render_page("settings.html", "settings")

    @app.get("/setup", include_in_schema=False)
    def setup_page() -> FileResponse:
        return FileResponse(WEB_DIR / "setup.html")

    @app.get("/decisions", include_in_schema=False)
    def decisions_page() -> HTMLResponse:
        return render_page("decisions.html", "decisions")

    @app.get("/integrations", include_in_schema=False)
    def integrations_page() -> HTMLResponse:
        return render_page("integrations.html", "integrations")

    @app.get("/members", include_in_schema=False)
    def members_page() -> HTMLResponse:
        return render_page("members.html", "members")

    @app.get("/alerts", include_in_schema=False)
    def alerts_page() -> HTMLResponse:
        return render_page("alerts.html", "alerts")

    @app.get("/sync", include_in_schema=False)
    def sync_page() -> HTMLResponse:
        return render_page("sync.html", "sync")

    @app.get("/sources", include_in_schema=False)
    def sources_page() -> HTMLResponse:
        return render_page("sources.html", "sources")

    @app.get("/planning", include_in_schema=False)
    def planning_page() -> HTMLResponse:
        return render_page("planning.html", "planning")

    @app.get("/analytics", include_in_schema=False)
    def analytics_page() -> HTMLResponse:
        return render_page("analytics.html", "analytics")

    @app.get("/quality", include_in_schema=False)
    def quality_page() -> HTMLResponse:
        return render_page("quality.html", "quality")

    @app.get("/reports", include_in_schema=False)
    def reports_page() -> HTMLResponse:
        return render_page("reports.html", "reports")

    @app.get(f"{settings.api_v1_prefix}/identity", tags=["meta"], summary="Service identity")
    def identity() -> dict[str, object]:
        return {
            "product": settings.app_name,
            "category": settings.product_category,
            "tagline": settings.tagline,
            "version": settings.version,
            "environment": settings.environment,
            "phase": "0 and 1 - foundation and identity",
            "docs": "/docs",
            "openapi": "/openapi.json",
            "health": "/health",
            "api": settings.api_v1_prefix,
            "site": "/",
        }

    @app.middleware("http")
    async def timing(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Process-Time-Ms"] = f"{(time.perf_counter() - started) * 1000:.1f}"
        return response

    return app


app = create_app()
