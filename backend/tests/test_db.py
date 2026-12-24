"""The database layer is exercised for real, not mocked."""

from __future__ import annotations

import uuid
from pathlib import Path

from app.core.config import Settings
from app.db.engine import build_engine
from app.db.health import check_database


def test_engine_completes_a_round_trip(tmp_path: Path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'rt.db'}")
    engine = build_engine(settings)
    ok, error = check_database(engine)
    assert (ok, error) == (True, None)
    engine.dispose()


def test_sqlite_file_is_created_on_connect(tmp_path: Path):
    database_file = tmp_path / "created.db"
    engine = build_engine(Settings(_env_file=None, database_url=f"sqlite:///{database_file}"))
    check_database(engine)
    assert database_file.exists()
    engine.dispose()


def test_missing_database_reports_the_reason(tmp_path: Path):
    missing_dir = tmp_path / f"missing-{uuid.uuid4().hex}" / "db.sqlite"
    engine = build_engine(Settings(_env_file=None, database_url=f"sqlite:///{missing_dir}"))
    ok, error = check_database(engine)
    assert ok is False
    assert error and "OperationalError" in error
    engine.dispose()
