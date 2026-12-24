"""Alembic environment for DA.HEMA Intelligence.

The URL resolution order is: an explicitly passed connection, then
``DAHEMA_DATABASE_URL``, then ``alembic.ini``, then the application settings.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.db.base import Base  # noqa: E402
from app.modules.audit import models as audit_models  # noqa: E402,F401
from app.modules.data import models as data_models  # noqa: E402,F401
from app.modules.decisions import models as decision_models  # noqa: E402,F401
from app.modules.identity import models as identity_models  # noqa: E402,F401

config = context.config
target_metadata = Base.metadata


def get_url() -> str:
    """One source of truth: the application settings.

    They already resolve DAHEMA_DATABASE_URL, and on a host with a mounted
    volume they fall back to the database file on that volume. Reading
    alembic.ini first would let the two disagree, which is how a fresh deploy
    ends up migrating an empty file while the app reads another.
    """

    configured = os.environ.get("DAHEMA_DATABASE_URL")
    if configured:
        return configured
    from app.core.config import get_settings

    from_settings = get_settings().database_url
    if from_settings:
        return from_settings
    return config.get_main_option("sqlalchemy.url") or "sqlite:///./dahema_dev.db"


def run_migrations_offline() -> None:
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    existing_connection = config.attributes.get("connection")
    if existing_connection is not None:
        context.configure(
            connection=existing_connection,
            target_metadata=target_metadata,
            compare_type=True,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = get_url()
    engine = engine_from_config(
        configuration, prefix="sqlalchemy.", poolclass=pool.NullPool
    )
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
