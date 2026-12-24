"""A start-up check for the one dependency FastAPI cannot work without silently.

FastAPI raises at import time when a route declares ``Form`` or ``File`` and
``python-multipart`` is missing. That error is easy to miss in a development
environment where the package happens to be installed for another reason, and
the result is a server that cannot start on a clean install.

This module finds the routes that need the package and refuses to let the
application start without it, with a message that names the fix. It runs inside
``create_app`` so it cannot be skipped by starting the server differently.
"""

from __future__ import annotations

from fastapi import FastAPI, params

INSTALL_HINT = (
    'python-multipart is required because this application has file-upload routes. '
    'Install the dependencies with "pip install -r requirements.txt" (python-multipart '
    "is listed there) and start the server again."
)


def _walk(routes) -> list:
    """Every route, descending into mounted and lazily included routers."""

    found = []
    for route in routes:
        found.append(route)
        inner = getattr(route, "routes", None)
        if inner:
            found.extend(_walk(inner))
        original = getattr(route, "original_router", None)
        if original is not None:
            found.extend(_walk(original.routes))
    return found


def form_route_paths(app: FastAPI) -> list[str]:
    """Every route whose handler declares a Form or File parameter."""

    paths: list[str] = []
    for route in _walk(app.routes):
        dependant = getattr(route, "dependant", None)
        if dependant is None:
            continue
        for parameter in getattr(dependant, "body_params", []):
            field_info = getattr(parameter, "field_info", None)
            if isinstance(field_info, (params.Form, params.File)):
                paths.append(getattr(route, "path", "<unknown>"))
                break
    return paths


def require_multipart(app: FastAPI) -> None:
    """Raise a clear RuntimeError when a form route exists without the package."""

    paths = form_route_paths(app)
    if not paths:
        return
    try:
        import multipart  # noqa: F401
    except ImportError as error:  # ModuleNotFoundError is a subclass
        raise RuntimeError(INSTALL_HINT + " Routes that need it: " + ", ".join(sorted(set(paths)))) from error
