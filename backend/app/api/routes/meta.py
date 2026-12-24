"""Versioned API metadata."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request

router = APIRouter(tags=["meta"])


@router.get("/meta", summary="Build and capability metadata")
def meta(request: Request) -> dict[str, object]:
    settings = request.app.state.settings
    engine = getattr(request.app.state, "engine", None)
    database: dict[str, str] = {"driver": settings.database_url.split("://", 1)[0]}
    if engine is not None and engine.url.get_backend_name() == "sqlite":
        name = engine.url.database or ""
        database["path"] = str(Path(name).resolve()) if name and name != ":memory:" else name

    return {
        "database": database,
        "product": settings.app_name,
        "version": settings.version,
        "environment": settings.environment,
        "phase": 0,
        "implemented": ["configuration", "structured logging", "request ids", "health probes"],
        "planned": [
            "authentication",
            "organisations and RBAC",
            "data management",
            "analytics",
            "forecasting",
            "optimisation",
            "decision management",
        ],
    }
