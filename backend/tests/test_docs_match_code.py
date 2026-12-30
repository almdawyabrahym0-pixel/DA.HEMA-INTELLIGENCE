"""Every API path written in the documentation is a route that exists.

Documentation drifts by a word at a time: a route renamed, a page that says
"planned" about something that shipped, a path that moved. This test reads the
paths out of README.md and docs/*.md and asks the application whether each one
is really there, so the drift fails the build instead of reaching a customer who
tries what the page promised.
"""

from __future__ import annotations

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DOCS = [PROJECT_ROOT / "README.md"] + sorted((PROJECT_ROOT / "docs").glob("*.md"))

# /api/v1/... up to the first character that cannot be part of a path.
PATH_RE = re.compile(r"/api/v1/[A-Za-z0-9_\-{}/.]+")


def _normalise(path: str) -> str:
    path = path.rstrip(".,;:)|`*'\"")
    path = re.sub(r"\{[^}]*\}", "{param}", path)
    return path.rstrip("/") or "/"


def _routes() -> set[str]:
    from app.core.config import Settings
    from app.main import create_app

    app = create_app(Settings(_env_file=None, environment="test"))
    # The OpenAPI document is the API as a client sees it, prefixes included;
    # walking app.routes misses the routers the app mounts.
    schema = app.openapi()
    return {_normalise(path) for path in schema.get("paths", {})}


def _documented() -> dict[str, list[str]]:
    """path -> the documents that mention it."""

    mentions: dict[str, list[str]] = {}
    for document in DOCS:
        text = document.read_text(encoding="utf-8")
        for match in PATH_RE.findall(text):
            path = _normalise(match)
            # A bare prefix is prose, not a claim about a route.
            if path in ("/api/v1", "/api/v1/"):
                continue
            mentions.setdefault(path, []).append(document.name)
    return mentions


def test_every_documented_api_path_exists():
    routes = _routes()
    documented = _documented()
    assert documented, "the documentation names no API path at all"

    missing = {
        path: sorted(set(where)) for path, where in documented.items() if path not in routes
    }
    assert not missing, "documented paths that are not routes: " + repr(missing)


def test_the_documented_surface_is_most_of_the_real_one():
    """A guard against documenting only a corner of the API."""

    routes = _routes()
    documented = set(_documented())
    assert len(documented & routes) >= len(routes) * 0.5, (
        f"only {len(documented & routes)} of {len(routes)} routes appear in the documentation"
    )
