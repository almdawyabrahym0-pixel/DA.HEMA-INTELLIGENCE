#!/bin/sh
# The container start sequence, and the only one.
#
# Every step is checked. If migrations fail, or if the schema is not actually
# there afterwards, the container stops instead of serving an empty database and
# answering every request with "no such table".
set -eu

echo "[start] working directory: $(pwd)"
echo "[start] python: $(python --version 2>&1)"
echo "[start] port: ${PORT:-8000}"

echo "[start] resolving the database"
python - <<'PY'
from app.core.config import get_settings

settings = get_settings()
url = settings.database_url
path = url.split("sqlite:///")[-1] if url.startswith("sqlite://") else url
import os
if url.startswith("sqlite://"):
    print("[start] database: " + os.path.abspath(path))
else:
    print("[start] database: " + url.split("@")[-1])
print("[start] volume dir: " + settings.volume_dir + (" (mounted)" if os.path.isdir(settings.volume_dir) else " (not mounted)"))
print("[start] uploads: " + settings.uploads_dir)
PY

echo "[start] checking that the database outlives this container"
if ! python - <<'PYGUARD'
import os, sys
from app.core.config import get_settings
from app.api.routes.health import storage_is_persistent
from app.db.engine import build_engine

settings = get_settings()
if settings.environment not in ("production", "staging"):
    sys.exit(0)
engine = build_engine(settings)
if storage_is_persistent(engine) is False:
    if os.environ.get("DAHEMA_REQUIRE_DURABLE_STORAGE") != "1":
        print("[start] WARNING: the database is inside the container and will be "
              "lost on the next deploy. Set DAHEMA_DATABASE_URL to a Postgres URL, "
              "or mount a volume at /data.")
        sys.exit(0)
    print("[start] FATAL: this deployment would lose its database on the next deploy.")
    print("[start] The database is a file on the container filesystem. Either set")
    print("[start] DAHEMA_DATABASE_URL to a Postgres connection string, or mount a")
    print("[start] volume at /data. Set DAHEMA_REQUIRE_DURABLE_STORAGE=1 to make")
    print("[start] this a hard failure instead of a warning.")
    sys.exit(1)
PYGUARD
then
  echo "[start] storage: durable"
else
  echo "[start] refusing to start: storage would be lost on the next deploy"
  exit 1
fi

echo "[start] running migrations"
if ! alembic upgrade head; then
  echo "[start] FATAL: migrations failed. The container will not serve an unmigrated database."
  exit 1
fi

echo "[start] migration revision now:"
python - <<'PY'
import sqlite3
from app.core.config import get_settings

url = get_settings().database_url
if url.startswith("sqlite://"):
    path = url.split("sqlite:///")[-1]
    try:
        row = sqlite3.connect(path).execute("select version_num from alembic_version").fetchone()
        print("[start] alembic revision: " + (row[0] if row else "none recorded"))
    except Exception as error:
        print("[start] alembic revision: could not be read (" + str(error) + ")")
else:
    print("[start] alembic revision: recorded in the server's alembic_version table")
PY

echo "[start] seeding reference data"
if ! python scripts/seed_reference_data.py; then
  echo "[start] FATAL: seeding failed."
  exit 1
fi

echo "[start] checking the schema before serving"
if ! python - <<'PY'
import sys
from sqlalchemy import inspect

from app.core.config import get_settings
from app.db.engine import build_engine

settings = get_settings()
engine = build_engine(settings)
tables = set(inspect(engine).get_table_names())
required = {"permissions", "roles", "users", "memberships", "datasets", "decisions"}
missing = sorted(required - tables)
if missing:
    print("[start] FATAL: the database at this URL has no " + ", ".join(missing) + " table(s).")
    print("[start] tables found: " + (", ".join(sorted(tables)) or "none"))
    sys.exit(1)
print("[start] schema ok: " + str(len(tables)) + " tables")
PY
then
  echo "[start] FATAL: the database is not migrated. Refusing to serve."
  exit 1
fi

echo "[start] starting the server"
exec uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port "${PORT:-8000}" \
  --proxy-headers --forwarded-allow-ips='*'
