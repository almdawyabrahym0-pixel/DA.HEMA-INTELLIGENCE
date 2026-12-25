"""What can be checked about PostgreSQL without a PostgreSQL server.

This environment has the PostgreSQL client tools but not the server, and no
Docker, so a real database cannot be started here. These tests check what can
be checked offline and say so: every table compiles under the PostgreSQL
dialect, the engine builds for a PostgreSQL URL, and no migration carries a
construct that only SQLite understands.

A real run against a real server is documented in docs/POSTGRES.md and has to
be done where a server exists. These tests do not stand in for it.
"""

from __future__ import annotations

import pathlib

import pytest
from sqlalchemy.schema import CreateTable
from sqlalchemy.dialects import postgresql

from app.core.config import Settings
from app.db.base import Base
from app.db.engine import build_engine

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[2]
MIGRATIONS = PROJECT_ROOT / "migrations" / "versions"

# Imports exist to register every model on Base.metadata.
from app.modules.alerts import models as _alerts  # noqa: F401,E402
from app.modules.analytics import query as _query  # noqa: F401,E402
from app.modules.audit import models as _audit  # noqa: F401,E402
from app.modules.data import models as _data  # noqa: F401,E402
from app.modules.decisions import models as _decisions  # noqa: F401,E402
from app.modules.delivery import models as _delivery  # noqa: F401,E402
from app.modules.execution import models as _execution  # noqa: F401,E402
from app.modules.identity import models as _identity  # noqa: F401,E402
from app.modules.notifications import models as _notifications  # noqa: F401,E402
from app.modules.webhooks import models as _webhooks  # noqa: F401,E402


def test_every_table_compiles_under_the_postgresql_dialect():
    dialect = postgresql.dialect()
    compiled = []
    for table in Base.metadata.sorted_tables:
        statement = str(CreateTable(table).compile(dialect=dialect))
        compiled.append(statement)
    assert len(compiled) > 20
    for statement in compiled:
        assert "CREATE TABLE" in statement


def test_the_engine_builds_for_a_postgresql_url():
    engine = build_engine(
        Settings(_env_file=None, database_url="postgresql+psycopg2://user:pass@localhost:5432/dahema")
    )
    try:
        assert engine.url.get_backend_name() == "postgresql"
        assert engine.dialect.name == "postgresql"
    finally:
        engine.dispose()


SQLITE_ONLY = ("PRAGMA ", "AUTOINCREMENT", "sqlite_master", "WITHOUT ROWID")


def test_no_migration_carries_a_sqlite_only_construct():
    offenders = []
    for path in sorted(MIGRATIONS.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for marker in SQLITE_ONLY:
            if marker in text:
                offenders.append((path.name, marker))
    assert offenders == []


def test_every_migration_declares_a_unique_revision_and_a_known_parent():
    revisions: dict[str, str | None] = {}
    for path in sorted(MIGRATIONS.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        revision = None
        parent = None
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("revision: str =") or stripped.startswith("revision ="):
                revision = stripped.split("=", 1)[1].strip().strip("'\"")
            elif stripped.startswith("down_revision"):
                tail = stripped.split("=", 1)[1].strip() if "=" in stripped else "None"
                parent = tail.strip().strip("'\"") if tail.startswith(("'", '"')) else None
        assert revision is not None, path.name
        assert revision not in revisions, "duplicate revision id: " + revision
        revisions[revision] = parent
    roots = [revision for revision, parent in revisions.items() if parent is None]
    assert len(roots) == 1, "expected exactly one root migration, found " + str(roots)
    for revision, parent in revisions.items():
        if parent is not None:
            assert parent in revisions, "unknown parent " + parent + " for " + revision


def test_platform_url_spellings_are_accepted():
    for url, expected in (
        ("postgres://user:pass@host:5432/db", "postgresql://user:pass@host:5432/db"),
        ("postgresql+psycopg2://user:pass@host:5432/db", "postgresql+psycopg2://user:pass@host:5432/db"),
        ("postgresql://user:pass@host:5432/db", "postgresql://user:pass@host:5432/db"),
    ):
        assert Settings(_env_file=None, database_url=url).database_url == expected


def test_an_unknown_database_scheme_is_refused():
    with pytest.raises(Exception):
        Settings(_env_file=None, database_url="mysql://user:pass@host/db")


def test_the_app_takes_the_database_url_a_host_exports(monkeypatch):
    """A Neon or Railway connection string is picked up without renaming it."""

    from app.core.config import Settings

    for name in ("DATABASE_URL", "POSTGRES_URL", "DAHEMA_DATABASE_URL"):
        for other in ("DATABASE_URL", "POSTGRES_URL", "POSTGRESQL_URL", "DAHEMA_DATABASE_URL"):
            monkeypatch.delenv(other, raising=False)
        monkeypatch.setenv(name, "postgresql://user:pass@host:5432/db?sslmode=require")
        settings = Settings()
        assert settings.database_url.startswith("postgresql://"), name


def test_a_postgres_url_builds_a_postgres_engine_and_counts_as_durable(monkeypatch):
    """The engine speaks the right dialect, and storage is reported durable.

    This is the difference between a deployment that loses its data on every
    deploy and one that does not, so both halves are asserted here.
    """

    from app.api.routes.health import storage_is_persistent
    from app.core.config import Settings
    from app.db.engine import build_engine

    monkeypatch.setenv("DAHEMA_DATABASE_URL", "postgresql://user:pass@host:5432/db?sslmode=require")
    settings = Settings()
    engine = build_engine(settings)
    assert engine.dialect.name == "postgresql"
    assert storage_is_persistent(engine) is True
    engine.dispose()


def test_every_foreign_key_column_is_declared_as_a_uuid():
    """A UUID foreign key written as VARCHAR cannot be created on PostgreSQL.

    The data_sources migration declared its key columns as String(36) while the
    table it points at uses Uuid. SQLite stores both as text so nothing noticed
    until the migrations ran against a real PostgreSQL server, which refused
    with "incompatible types: character varying and uuid". This test reads the
    migrations and fails if a 36-character string comes back.
    """

    import re

    offenders = []
    for migration in sorted((pathlib.Path(__file__).resolve().parents[2] / "migrations" / "versions").glob("*.py")):
        text = migration.read_text(encoding="utf-8")
        for match in re.finditer(r'sa\.Column\(\s*"([a-z_]+)"[^\n]*String\(length=36\)', text):
            offenders.append((migration.name, match.group(1)))
    assert not offenders, "these key columns must be sa.Uuid(): %s" % offenders
