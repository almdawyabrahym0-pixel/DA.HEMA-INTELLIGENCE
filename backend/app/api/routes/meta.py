"""Versioned API metadata."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter(tags=["meta"])


class DatabaseInfo(BaseModel):
    driver: str
    path: str | None = None


class MetaResponse(BaseModel):
    product: str
    version: str
    environment: str
    phase: int
    implemented: list[str]
    planned: list[str]
    database: DatabaseInfo


@router.get("/meta", summary="Build and capability metadata")
def meta(request: Request) -> MetaResponse:
    settings = request.app.state.settings
    engine = getattr(request.app.state, "engine", None)
    database = DatabaseInfo(driver=settings.database_url.split("://", 1)[0])
    if engine is not None and engine.url.get_backend_name() == "sqlite":
        name = engine.url.database or ""
        database.path = str(Path(name).resolve()) if name and name != ":memory:" else name

    return MetaResponse(
        database=database,
        product=settings.app_name,
        version=settings.version,
        environment=settings.environment,
        phase=0,
        implemented=[
            "configuration",
            "structured logging",
            "request ids",
            "health probes",
            "identity schema and migrations",
            "authentication (login, logout, sessions, password reset)",
            "tenant scoping",
            "permission enforcement",
            "append-only audit trail",
        ],
        planned=[
            "organisation and user administration endpoints",
            "data management",
            "analytics",
            "forecasting",
            "optimisation",
            "decision management",
        ],
    )
