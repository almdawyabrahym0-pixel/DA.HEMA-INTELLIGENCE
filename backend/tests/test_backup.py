"""Backup and restore, proven by restoring.

A backup that has never been restored is a hope. These tests make a database
with rows in it, back it up, damage the live database, restore the backup, and
assert the rows come back with the same schema version.
"""

from __future__ import annotations

import importlib.util
import pathlib
import sqlite3

import pytest

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "scripts" / "backup.py"


def _load():
    spec = importlib.util.spec_from_file_location("backup_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def database(tmp_path, migrated_engine):
    path = tmp_path / "live.db"
    engine_url = migrated_engine.url.database
    source = sqlite3.connect(engine_url)
    destination = sqlite3.connect(str(path))
    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()
    connection = sqlite3.connect(str(path))
    try:
        connection.execute(
            "INSERT INTO organizations (id, name, slug, status, created_at, updated_at)"
            " VALUES (?, 'Backup Co', 'backup-co', 'active', '2026-12-25 00:00:00', '2026-12-25 00:00:00')",
            ("11111111-1111-1111-1111-111111111111",),
        )
        connection.commit()
    finally:
        connection.close()
    return path


def test_a_backup_reports_its_tables_rows_and_schema_version(tmp_path, database):
    backup = _load()
    report = backup.save(str(database), str(tmp_path / "copy.db"))
    assert report["integrity"] == "ok"
    assert report["tables"] > 10
    assert report["rows"] >= 1
    assert report["schema_version"]


def test_a_restore_brings_the_rows_back(tmp_path, database):
    backup = _load()
    target = tmp_path / "copy.db"
    backup.save(str(database), str(target))

    connection = sqlite3.connect(str(database))
    try:
        connection.execute("DELETE FROM organizations")
        connection.commit()
        assert connection.execute("SELECT count(*) FROM organizations").fetchone()[0] == 0
    finally:
        connection.close()

    backup.restore(str(target), str(database))
    connection = sqlite3.connect(str(database))
    try:
        names = [row[0] for row in connection.execute("SELECT name FROM organizations")]
    finally:
        connection.close()
    assert names == ["Backup Co"]
    assert (tmp_path / "live.db.before-restore").exists()


def test_a_backup_that_is_not_a_database_is_refused(tmp_path):
    backup = _load()
    junk = tmp_path / "junk.db"
    junk.write_text("this is not a database", encoding="utf-8")
    with pytest.raises(SystemExit):
        backup.verify(str(junk))


def test_saving_never_overwrites_an_existing_backup(tmp_path, database):
    backup = _load()
    target = tmp_path / "copy.db"
    backup.save(str(database), str(target))
    with pytest.raises(SystemExit):
        backup.save(str(database), str(target))
