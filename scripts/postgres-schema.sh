#!/usr/bin/env bash
# Write the schema this project's migrations produce for PostgreSQL, without a
# server: alembic runs in offline mode and prints the DDL it would execute.
#
#   ./scripts/postgres-schema.sh > docs/postgres-schema.sql
#
# This proves the migrations are expressible in PostgreSQL. It does not prove
# they have been run against a server; see docs/POSTGRES.md.
set -euo pipefail
cd "$(dirname "$0")/.."
DAHEMA_DATABASE_URL="${DAHEMA_DATABASE_URL:-postgresql://user:pass@localhost:5432/dahema}" \
  PYTHONPATH=backend \
  .venv/bin/python -m alembic upgrade head --sql
