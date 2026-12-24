"""Liveness and readiness probes."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response, status

from app.db.health import check_database

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness probe")
def liveness() -> dict[str, str]:
    """Process is up. Deliberately does not touch the database."""
    return {"status": "ok", "service": "dahema-api"}


@router.get("/health/ready", summary="Readiness probe")
def readiness(request: Request, response: Response) -> dict[str, object]:
    """Dependencies are usable. Checks a real database round trip."""
    engine = getattr(request.app.state, "engine", None)
    if engine is None:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "degraded",
            "components": {"database": {"status": "error", "error": "engine not configured"}},
        }
    ok, error = check_database(engine)
    components = {"database": {"status": "ok" if ok else "error", "error": error}}
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "degraded", "components": components}
    return {"status": "ok", "components": components}
