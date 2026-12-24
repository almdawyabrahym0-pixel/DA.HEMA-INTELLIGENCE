"""Database health probe used by the readiness endpoint."""

from __future__ import annotations

import logging

from sqlalchemy import text
from sqlalchemy.engine import Engine

logger = logging.getLogger("dahema.db")


def check_database(engine: Engine) -> tuple[bool, str | None]:
    """Return ``(ok, error)`` for a real round trip to the database."""
    try:
        with engine.connect() as connection:
            value = connection.execute(text("SELECT 1")).scalar_one()
    except Exception as exc:  # noqa: BLE001 - the reason is reported, not swallowed
        logger.warning("database_health_check_failed", extra={"path": "db"})
        return False, f"{type(exc).__name__}: {exc}"
    if value != 1:
        return False, f"unexpected probe result: {value!r}"
    return True, None
