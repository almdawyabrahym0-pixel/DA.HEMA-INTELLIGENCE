#!/usr/bin/env python3
"""Back up and restore the SQLite database, without stopping the app.

``sqlite3.Connection.backup`` copies a database consistently while it is being
written, which a plain file copy does not. The backup is verified before it is
called a backup: an integrity check and a table count, and the restore refuses a
file that fails either.

    python3 scripts/backup.py save --database /data/app.db --to /backups/app-2026-12-25.db
    python3 scripts/backup.py verify --backup /backups/app-2026-12-25.db
    python3 scripts/backup.py restore --backup /backups/app-2026-12-25.db --database /data/app.db

For PostgreSQL use pg_dump, which is documented in docs/BACKUP.md; this script
is for the SQLite install.
"""

from __future__ import annotations

import argparse
import pathlib
import sqlite3
import sys


def save(database: str, target: str) -> dict:
    source_path = pathlib.Path(database)
    if not source_path.exists():
        raise SystemExit("no database at " + database)
    target_path = pathlib.Path(target)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if target_path.exists():
        raise SystemExit("refusing to overwrite " + str(target_path))
    source = sqlite3.connect(str(source_path))
    try:
        destination = sqlite3.connect(str(target_path))
        try:
            source.backup(destination)
        finally:
            destination.close()
    finally:
        source.close()
    return verify(str(target_path))


def verify(backup: str) -> dict:
    path = pathlib.Path(backup)
    if not path.exists():
        raise SystemExit("no backup at " + backup)
    try:
        connection = sqlite3.connect(str(path))
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
    except sqlite3.DatabaseError as error:
        raise SystemExit("that file is not a database: " + str(error))
    try:
        if integrity != "ok":
            raise SystemExit("backup failed its integrity check: " + str(integrity))
        tables = connection.execute(
            "SELECT count(*) FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        ).fetchone()[0]
        rows = 0
        for (name,) in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall():
            rows += connection.execute('SELECT count(*) FROM "' + name + '"').fetchone()[0]
        version = None
        try:
            version = connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        except sqlite3.Error:
            version = None
    finally:
        connection.close()
    if tables == 0:
        raise SystemExit("backup has no tables, so it is not a backup")
    return {
        "backup": str(path),
        "bytes": path.stat().st_size,
        "integrity": integrity,
        "tables": tables,
        "rows": rows,
        "schema_version": version,
    }


def restore(backup: str, database: str) -> dict:
    report = verify(backup)
    target_path = pathlib.Path(database)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if target_path.exists():
        aside = target_path.with_suffix(target_path.suffix + ".before-restore")
        target_path.replace(aside)
    source = sqlite3.connect(str(backup))
    try:
        destination = sqlite3.connect(str(target_path))
        try:
            source.backup(destination)
        finally:
            destination.close()
    finally:
        source.close()
    report["restored_to"] = str(target_path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("save", "verify", "restore"))
    parser.add_argument("--database", default="/data/app.db")
    parser.add_argument("--backup", default="")
    parser.add_argument("--to", default="")
    args = parser.parse_args()
    if args.action == "save":
        if not args.to:
            raise SystemExit("--to is required for save")
        report = save(args.database, args.to)
    elif args.action == "verify":
        if not args.backup:
            raise SystemExit("--backup is required for verify")
        report = verify(args.backup)
    else:
        if not args.backup:
            raise SystemExit("--backup is required for restore")
        report = restore(args.backup, args.database)
    for key, value in report.items():
        print(key + ": " + str(value))
    return 0


if __name__ == "__main__":
    sys.exit(main())
