#!/usr/bin/env bash
# Prove that a clean install starts.
#
# Builds a throwaway virtual environment from requirements.txt alone, migrates an
# empty database, seeds it, creates an owner, starts the server and asks it for
# /health and for a route that needs python-multipart. This is the check that
# would have caught the missing python-multipart dependency before a user did.
#
# Usage: scripts/verify_clean_install.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="$(mktemp -d)"
PORT="${PORT:-8077}"
export DAHEMA_DATABASE_URL="sqlite:///$WORK/clean.db"
export DAHEMA_ENVIRONMENT=test

cleanup() {
  if [ -n "${SERVER_PID:-}" ]; then kill "$SERVER_PID" 2>/dev/null || true; fi
  rm -rf "$WORK"
}
trap cleanup EXIT

echo "[1/6] fresh virtual environment in $WORK"
python3 -m venv "$WORK/venv"
"$WORK/venv/bin/python" -m pip install --quiet --upgrade pip
"$WORK/venv/bin/python" -m pip install --quiet -r "$ROOT/requirements.txt"

echo "[2/6] migrations on an empty database"
cd "$ROOT"
"$WORK/venv/bin/python" -m alembic upgrade head

echo "[3/6] reference data"
"$WORK/venv/bin/python" scripts/seed_reference_data.py

echo "[4/6] owner account"
echo "CleanInstallPass123!" | "$WORK/venv/bin/python" scripts/create_owner.py \
  --email clean@install.test --name "Clean Install" --org "Clean Install Co" --password-stdin

echo "[5/6] starting the server on port $PORT"
"$WORK/venv/bin/python" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port "$PORT" \
  > "$WORK/server.log" 2>&1 &
SERVER_PID=$!
for _ in $(seq 1 40); do
  if curl -fsS "http://127.0.0.1:$PORT/health" > /dev/null 2>&1; then break; fi
  sleep 1
done

echo "[6/6] asking the running server"
curl -fsS "http://127.0.0.1:$PORT/health" > /dev/null || { echo "health check failed"; cat "$WORK/server.log"; exit 1; }
STATUS=$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$PORT/api/v1/data/datasets")
if [ "$STATUS" != "401" ]; then
  echo "the upload route answered $STATUS instead of 401: the form routes did not load"
  cat "$WORK/server.log"
  exit 1
fi
curl -fsS -o /dev/null "http://127.0.0.1:$PORT/" || { echo "the site did not render"; exit 1; }

echo "clean install verified: server started, form routes loaded, site rendered"
