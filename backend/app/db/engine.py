"""Engine factory.

SQLite is the zero-configuration local database; PostgreSQL is the production
target. Both are free and open source.
"""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.core.config import Settings, get_settings


def _connect_args(database_url: str) -> dict[str, object]:
    if database_url.startswith("sqlite://"):
        # FastAPI runs handlers on a thread pool.
        return {"check_same_thread": False}
    return {}


def build_engine(settings: Settings | None = None) -> Engine:
    settings = settings or get_settings()
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        connect_args=_connect_args(settings.database_url),
        future=True,
    )
