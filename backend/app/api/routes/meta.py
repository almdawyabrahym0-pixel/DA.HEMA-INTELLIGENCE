"""Versioned API metadata."""

from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter(tags=["meta"])


@router.get("/meta", summary="Build and capability metadata")
def meta(request: Request) -> dict[str, object]:
    settings = request.app.state.settings
    return {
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
