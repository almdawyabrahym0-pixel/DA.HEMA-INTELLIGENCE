#!/usr/bin/env bash
# Start the API for local development (Linux/macOS).
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python -m uvicorn app.main:app --app-dir backend --reload --port 8000
