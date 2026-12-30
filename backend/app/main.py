"""FastAPI application entry point.

The process serves three things from one address: the API under ``/api/v1``,
the pages of the application, and the marketing page. Configuration, structured
logging, request correlation, the error envelope and the health probes are
described in ``docs/ARCHITECTURE.md``; what the product actually does is in
``README.md``.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

from fastapi import FastAPI, Request, Response, status
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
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
    overview,
    preferences,
    reports,
    setup,
    webhooks,
)
from app.core.config import Settings, get_settings
from app.api.deps import CSRF_COOKIE, SESSION_COOKIE, csrf_value_for
from app.modules.identity.auth import InvalidSessionError, resolve_principal
from app.web.shell import render as render_page
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.request_id import RequestIDMiddleware
from app.db.engine import build_engine

WEB_DIR = Path(__file__).resolve().parent / "web"

DESCRIPTION = (
    "DA.HEMA Intelligence - Decision Intelligence Operating System. "
    "Import operational data, see every figure next to the formula it came "
    "from, forecast with a measured error, plan purchases under real "
    "constraints, and record decisions that a named person approves. "
    "Endpoints are grouped by module: data, analytics, reports, decisions, "
    "orders, alerts, delivery, members, API keys and webhooks."
)


def _hide_reset_form(html: str) -> str:
    """Hide the reset request form in the served page, whatever its attributes.

    The tag carries more attributes than it used to (``novalidate`` came with
    the app's own messages), and matching the whole tag meant the form silently
    stopped being hidden when no mail sender is configured.
    """

    def add_class(match: "re.Match[str]") -> str:
        tag = match.group(0)
        if "class=" in tag:
            return tag
        return tag[:-1].rstrip() + ' class="hidden">'

    return re.sub(r'<form[^>]*id="request-form"[^>]*>', add_class, html)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description=DESCRIPTION,
        docs_url=None,  # served below, from assets on this machine
        redoc_url=None,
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
    app.include_router(overview.router, prefix=settings.api_v1_prefix)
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

    def _html(name: str) -> FileResponse:
        """A page file, marked so no cache keeps an old copy after a deploy."""

        return FileResponse(WEB_DIR / name, headers={"Cache-Control": "no-store"})

    app.mount("/assets", StaticFiles(directory=WEB_DIR / "assets"), name="assets")

    # The tab icon and the icons a phone uses when the site is saved to a home
    # screen. Browsers ask for /favicon.ico whether or not a page links it, and
    # the rest are requested at the paths the pages name, so each file gets its
    # own route rather than living under /assets.
    ICONS_DIR = WEB_DIR / "icons"

    def _icon(name: str, media_type: str) -> FileResponse:
        return FileResponse(ICONS_DIR / name, media_type=media_type)

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon_ico() -> FileResponse:
        return _icon("favicon.ico", "image/x-icon")

    @app.get("/favicon-16x16.png", include_in_schema=False)
    def favicon_16x16() -> FileResponse:
        return _icon("favicon-16x16.png", "image/png")

    @app.get("/favicon-32x32.png", include_in_schema=False)
    def favicon_32x32() -> FileResponse:
        return _icon("favicon-32x32.png", "image/png")

    @app.get("/favicon-48x48.png", include_in_schema=False)
    def favicon_48x48() -> FileResponse:
        return _icon("favicon-48x48.png", "image/png")

    @app.get("/favicon-192x192.png", include_in_schema=False)
    def favicon_192x192() -> FileResponse:
        return _icon("favicon-192x192.png", "image/png")

    @app.get("/favicon-512x512.png", include_in_schema=False)
    def favicon_512x512() -> FileResponse:
        return _icon("favicon-512x512.png", "image/png")

    @app.get("/favicon-maskable-512x512.png", include_in_schema=False)
    def favicon_maskable_512x512() -> FileResponse:
        return _icon("favicon-maskable-512x512.png", "image/png")

    @app.get("/apple-touch-icon.png", include_in_schema=False)
    def apple_touch_icon() -> FileResponse:
        return _icon("apple-touch-icon.png", "image/png")

    @app.get("/site.webmanifest", include_in_schema=False)
    def site_webmanifest() -> FileResponse:
        # The manifest sits beside the pages, not with the icons: it describes
        # the site, and only its icon entries point at the files above.
        return FileResponse(WEB_DIR / "site.webmanifest", media_type="application/manifest+json")

    # The API documentation is served from files that ship with the app, not
    # from a CDN: a page that needs the internet to explain the API is no use
    # on a machine that has none (QA-010).
    def _signed_in(request: Request) -> bool:
        token = (request.cookies.get(SESSION_COOKIE) or "").strip()
        if not token:
            return False
        session = request.app.state.session_factory()
        try:
            resolve_principal(session, token)
            return True
        except InvalidSessionError:
            return False
        finally:
            session.close()

    @app.get("/docs", include_in_schema=False)
    def api_docs(request: Request) -> Response:
        # The reference is a developer page, not a public one: a visitor who
        # finds the URL gets the sign-in page instead of a wall of English.
        if not _signed_in(request):
            return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
        return get_swagger_ui_html(
            openapi_url=app.openapi_url or "/openapi.json",
            title=app.title + " - API documentation",
            swagger_js_url="/assets/vendor/swagger-ui-bundle.js",
            swagger_css_url="/assets/vendor/swagger-ui.css",
        )

    @app.get("/redoc", include_in_schema=False)
    def api_redoc(request: Request) -> Response:
        if not _signed_in(request):
            return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
        return get_redoc_html(
            openapi_url=app.openapi_url or "/openapi.json",
            title=app.title + " - API reference",
        )

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def site() -> FileResponse:
        return _html("index.html")

    @app.get("/signup", response_class=HTMLResponse, include_in_schema=False)
    def signup_page() -> FileResponse:
        return _html("signup.html")

    # The three pages a visitor looks for before trusting a site with a file:
    # what the terms are, what is stored, and how to reach a person. They were
    # missing from the footer entirely (first-60-seconds review, 27 Dec 2026).
    @app.get("/terms", response_class=HTMLResponse, include_in_schema=False)
    def terms_page() -> FileResponse:
        return _html("terms.html")

    @app.get("/privacy", response_class=HTMLResponse, include_in_schema=False)
    def privacy_page() -> FileResponse:
        return _html("privacy.html")

    @app.get("/contact", response_class=HTMLResponse, include_in_schema=False)
    def contact_page(request: Request) -> HTMLResponse:
        """How to reach the person who runs this server.

        The address shown is the sender the server already uses for report
        email: a mailbox that exists because this deployment configured it,
        rather than an address typed into a page that nobody reads. When no
        sender is configured the line is left out and the public issue tracker
        below it is the route.
        """

        from html import escape

        html = (WEB_DIR / "contact.html").read_text(encoding="utf-8")
        sender = (getattr(request.app.state.settings, "smtp_from", "") or "").strip()
        if sender:
            block = (
                '<p class="legal-mail"><a class="legal-link" dir="ltr" href="mailto:%s">%s</a></p>'
                % (escape(sender), escape(sender))
            )
        else:
            block = ""
        return HTMLResponse(html.replace("<!--CONTACT_MAIL-->", block))

    @app.get("/reset", response_class=HTMLResponse, include_in_schema=False)
    def reset_page() -> HTMLResponse:
        """The reset page, with the mail decision already made on the server.

        With no sender configured the form can only fail, so the page is served
        saying so instead of relying on a script to hide it: a visitor on a slow
        connection, or a browser holding an older copy of the page's script,
        still reads why self-service reset is unavailable and who to ask. The
        email path is untouched - configure a sender (DAHEMA_SMTP_* or the
        Resend settings) and the same page serves the real form again.
        """

        from app.modules.notifications import email as mail

        html = (WEB_DIR / "reset.html").read_text(encoding="utf-8")
        if not mail.configured():
            # The form's own attributes change as the page is edited (novalidate
            # came later), so the tag is found by its id and hidden in place.
            # Matching the whole tag once stopped hiding it without a word.
            html = _hide_reset_form(html)
            html = html.replace(
                '<p class="sub" id="request-sub"',
                '<p class="sub hidden" id="request-sub"',
            )
            html = html.replace(
                '<p class="alert error hidden" id="request-nomail"',
                '<p class="alert error" id="request-nomail"',
            )
        return HTMLResponse(html)

    @app.get("/login", response_class=HTMLResponse, include_in_schema=False)
    def login_page() -> FileResponse:
        return _html("login.html")

    # An internal page needs a session before the browser is given any of it.
    # Until this existed the shell was served to anybody and a script sent the
    # visitor back to /login, so a request with no session still got a 200 and
    # an empty page (QA-011).
    def _page(request: Request, page: str, active: str) -> Response:
        token = (request.cookies.get(SESSION_COOKIE) or "").strip()
        if token:
            session = request.app.state.session_factory()
            try:
                resolve_principal(session, token)
            except InvalidSessionError:
                token = ""
            finally:
                session.close()
        if not token:
            return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
        return render_page(page, active)

    @app.get("/guide", response_class=HTMLResponse, include_in_schema=False)
    def guide_page(request: Request) -> Response:
        return _page(request, "guide.html", "guide")

    @app.get("/app", response_class=HTMLResponse, include_in_schema=False)
    def app_page(request: Request) -> Response:
        return _page(request, "app.html", "overview")

    @app.get("/executive", response_class=HTMLResponse, include_in_schema=False)
    def executive_page(request: Request) -> Response:
        return _page(request, "executive.html", "executive")

    @app.get("/invite/{token}", include_in_schema=False)
    def invite_page(token: str) -> FileResponse:
        return _html("invite.html")

    @app.get("/settings", include_in_schema=False)
    def settings_page(request: Request) -> Response:
        return _page(request, "settings.html", "settings")

    @app.get("/setup", include_in_schema=False)
    def setup_page() -> FileResponse:
        return _html("setup.html")

    @app.get("/decisions", include_in_schema=False)
    def decisions_page(request: Request) -> Response:
        return _page(request, "decisions.html", "decisions")

    @app.get("/integrations", include_in_schema=False)
    def integrations_page(request: Request) -> Response:
        return _page(request, "integrations.html", "integrations")

    @app.get("/members", include_in_schema=False)
    def members_page(request: Request) -> Response:
        return _page(request, "members.html", "members")

    @app.get("/alerts", include_in_schema=False)
    def alerts_page(request: Request) -> Response:
        return _page(request, "alerts.html", "alerts")

    @app.get("/sync", include_in_schema=False)
    def sync_page(request: Request) -> Response:
        return _page(request, "sync.html", "sync")

    @app.get("/sources", include_in_schema=False)
    def sources_page(request: Request) -> Response:
        return _page(request, "sources.html", "sources")

    @app.get("/planning", include_in_schema=False)
    def planning_page(request: Request) -> Response:
        return _page(request, "planning.html", "planning")

    @app.get("/analytics", include_in_schema=False)
    def analytics_page(request: Request) -> Response:
        return _page(request, "analytics.html", "analytics")

    @app.get("/quality", include_in_schema=False)
    def quality_page(request: Request) -> Response:
        return _page(request, "quality.html", "quality")

    @app.get("/reports", include_in_schema=False)
    def reports_page(request: Request) -> Response:
        return _page(request, "reports.html", "reports")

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

    @app.middleware("http")
    async def keep_the_csrf_cookie_current(request: Request, call_next):
        """Re-issue the CSRF cookie whenever it disagrees with the session.

        The two are issued together at sign-in, but they can drift apart: a
        deployment that replaced the key the value was derived from, a browser
        that dropped the cookie, a page that cleared it. The session cookie
        alone is enough to issue the right one again, so a read repairs the
        pair instead of leaving every write refused with "missing or invalid
        CSRF token" until the person signs out and in again (BUG-QA-007).
        """

        response = await call_next(request)
        if request.method in ("GET", "HEAD"):
            token = (request.cookies.get(SESSION_COOKIE) or "").strip()
            if token:
                expected = csrf_value_for(token)
                if request.cookies.get(CSRF_COOKIE) != expected:
                    response.set_cookie(
                        CSRF_COOKIE,
                        expected,
                        httponly=False,
                        samesite=settings.cookie_samesite,
                        path="/",
                        max_age=43200,
                        secure=settings.cookie_secure,
                    )
        return response

    return app


app = create_app()
