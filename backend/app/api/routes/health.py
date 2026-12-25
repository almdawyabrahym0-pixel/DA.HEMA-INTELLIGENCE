"""Liveness and readiness probes."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response, status

from sqlalchemy import inspect, text

from app.db.health import check_database

router = APIRouter(tags=["health"])

def storage_is_persistent(engine) -> bool | None:
    """Whether the database file sits on a mount that outlives the container.

    A SQLite file on a container filesystem is deleted with the container, so
    every deploy silently replaces the whole database. That is what happened on
    the hosted deployment: accounts and their data disappeared on a deploy. The
    probe answers the question instead of leaving it to be discovered.
    """

    import os

    if engine is None:
        return None
    if engine.url.get_backend_name() != "sqlite":
        # A server database is not part of the container, so a deploy cannot
        # take it with it.
        return True
    name = engine.url.database or ""
    if not name or name == ":memory:":
        return False
    directory = os.path.dirname(os.path.abspath(name)) or "/"
    try:
        return bool(os.path.ismount(directory))
    except OSError:
        return False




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
    components: dict[str, object] = {"database": {"status": "ok" if ok else "error", "error": error}}
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "degraded", "components": components}

    # The revision and the table count are what tell an operator whether this
    # process is serving the schema the code expects, not merely that a
    # connection could be opened.
    revision = None
    tables = 0
    try:
        tables = len(inspect(engine).get_table_names())
    except Exception as failure:
        components["schema"] = {"status": "error", "error": str(failure)[:200]}
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "degraded", "components": components}

    if tables == 0:
        from app.core.config import get_settings

        deployed = get_settings().environment in ("production", "staging")
        components["schema"] = {
            "status": "error" if deployed else "empty",
            "error": "the database has no tables",
        }
        if deployed:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "degraded", "components": components}

    try:
        with engine.connect() as connection:
            row = connection.execute(text("select version_num from alembic_version")).first()
            revision = row[0] if row else None
    except Exception:
        # A database built by the tests has no alembic_version table; the table
        # count already proves a schema exists, so this is reported, not fatal.
        revision = None

    components["schema"] = {"status": "ok", "revision": revision, "tables": tables}
    persistent = storage_is_persistent(engine)
    components["storage"] = {
        "status": "ok" if persistent is not False else "at risk",
        "persistent": persistent,
        "note": None if persistent is not False else (
            "the database is a file on the container filesystem: a deploy replaces it"
        ),
    }
    return {
        "status": "ok",
        "components": components,
        "revision": revision,
        "tables": tables,
        "storage_persistent": persistent,
    }
