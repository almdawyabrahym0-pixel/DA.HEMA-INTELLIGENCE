"""Smoke test against a running server.

Usage:
    python scripts/smoke_test.py [base_url]

Exits non-zero if any endpoint does not answer as expected. Uses only the
standard library so it runs anywhere.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

DEFAULT_BASE_URL = "http://127.0.0.1:8000"


def _headers(response) -> dict[str, str]:
    """HTTP header names are case-insensitive; normalise them once."""
    return {key.lower(): value for key, value in response.headers.items()}


def _maybe_json(raw: str) -> dict:
    try:
        value = json.loads(raw)
        return value if isinstance(value, dict) else {}
    except json.JSONDecodeError:
        return {}


def fetch(base_url: str, path: str) -> tuple[int, dict, dict]:
    request = urllib.request.Request(base_url + path, headers={"Accept": "*/*"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            raw = response.read().decode("utf-8")
            return response.status, _headers(response), _maybe_json(raw)
    except urllib.error.HTTPError as error:
        raw = error.read().decode("utf-8")
        return error.code, _headers(error), _maybe_json(raw)


def main() -> int:
    base_url = (sys.argv[1] if len(sys.argv) > 1 else DEFAULT_BASE_URL).rstrip("/")
    checks: list[tuple[str, bool, str]] = []

    status, headers, body = fetch(base_url, "/")
    checks.append(("root returns 200", status == 200, f"HTTP {status}"))
    checks.append(
        (
            "root names the product",
            body.get("product") == "DA.HEMA Intelligence",
            str(body.get("product")),
        )
    )
    checks.append(
        ("root echoes a request id", "x-request-id" in headers, str(headers.get("x-request-id")))
    )

    status, _, body = fetch(base_url, "/health")
    checks.append(("liveness is ok", status == 200 and body.get("status") == "ok", f"HTTP {status}"))

    status, _, body = fetch(base_url, "/health/ready")
    database = body.get("components", {}).get("database", {})
    checks.append(
        (
            "readiness reports the database",
            status == 200 and database.get("status") == "ok",
            f"HTTP {status}, database={database.get('status')}",
        )
    )

    status, _, body = fetch(base_url, "/api/v1/meta")
    checks.append(("meta reports phase 0", status == 200 and body.get("phase") == 0, f"HTTP {status}"))

    status, _, body = fetch(base_url, "/missing")
    checks.append(
        (
            "unknown route uses the error envelope",
            status == 404 and body.get("error", {}).get("code") == "http_404",
            f"HTTP {status}",
        )
    )

    failures = 0
    for name, passed, detail in checks:
        print(f"{'PASS' if passed else 'FAIL'}  {name}  ({detail})")
        failures += 0 if passed else 1
    print(f"\n{len(checks) - failures}/{len(checks)} checks passed against {base_url}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
