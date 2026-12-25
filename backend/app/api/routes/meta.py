"""Versioned API metadata."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.core.config import smtp_configured

router = APIRouter(tags=["meta"])


class DatabaseInfo(BaseModel):
    driver: str
    path: str | None = None
    persistent: bool | None = None


class MailInfo(BaseModel):
    configured: bool


class MetaResponse(BaseModel):
    product: str
    version: str
    environment: str
    phase: int
    implemented: list[str]
    planned: list[str]
    mail: MailInfo
    database: DatabaseInfo


@router.get("/meta", summary="Build and capability metadata")
def meta(request: Request) -> MetaResponse:
    settings = request.app.state.settings
    engine = getattr(request.app.state, "engine", None)
    database = DatabaseInfo(driver=settings.database_url.split("://", 1)[0])
    if engine is not None:
        from app.api.routes.health import storage_is_persistent

        # Persistent is answered for every engine, not only SQLite. It used to
        # be left as null on PostgreSQL, so the one deployment that is durable
        # was the one that could not say so.
        database.persistent = storage_is_persistent(engine)
        if engine.url.get_backend_name() == "sqlite":
            name = engine.url.database or ""
            database.path = str(Path(name).resolve()) if name and name != ":memory:" else name

    # This list is what the product actually does. It used to describe the
    # foundation only and call analytics, forecasting, optimisation and
    # decisions "planned" long after they shipped, which is the same false
    # statement the landing page made (review item 1). What is genuinely
    # missing is named in `planned`.
    return MetaResponse(
        database=database,
        product=settings.app_name,
        version=settings.version,
        environment=settings.environment,
        phase=9,
        mail=MailInfo(configured=smtp_configured(settings)),
        implemented=[
            "configuration, structured logging, request ids and health probes",
            "identity: sign-up, sign-in, sessions, password reset, invitations",
            "tenant scoping and permission enforcement on the server",
            "append-only audit trail",
            "data import (CSV, XLSX, JSON) with a measured quality report",
            "database sources and scheduled sync",
            "analytics: query builder, saved queries, charts and user-defined KPIs",
            "forecasting: scored models with prediction intervals",
            "optimisation: reorder points, purchase plans and scenario comparison",
            "decision records: detect, propose, assign, approve, execute, revise",
            "alerts, notifications, API keys, webhooks and scheduled report delivery",
            "reports in CSV, XLSX and PDF, in Arabic and English",
        ],
        planned=[
            "branches and departments screens",
            "a third-party security audit",
            "multi-worker deployment",
        ],
    )
