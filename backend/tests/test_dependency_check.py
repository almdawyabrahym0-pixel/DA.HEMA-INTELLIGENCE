"""Dependencies that a clean install must have, checked so they cannot slip again."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from app.core.form_check import form_route_paths, require_multipart
from app.main import create_app

REQUIREMENTS = Path(__file__).resolve().parents[2] / "requirements.txt"


def test_requirements_lists_python_multipart_pinned():
    text = REQUIREMENTS.read_text(encoding="utf-8")
    lines = [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]
    matches = [line for line in lines if line.startswith("python-multipart")]
    assert matches, "requirements.txt must list python-multipart: the app cannot start without it"
    assert "==" in matches[0], "pin the version, so a clean install is reproducible"


def test_the_application_really_has_form_routes():
    app = create_app()
    paths = form_route_paths(app)
    assert paths, "the upload routes should be detected; if this fails the check is blind"
    assert any("/datasets" in path for path in paths)


def test_a_missing_multipart_stops_start_up_with_a_useful_message(monkeypatch):
    app = create_app()
    # Simulate the package being absent: an import of a module set to None fails.
    monkeypatch.setitem(sys.modules, "multipart", None)
    with pytest.raises(RuntimeError) as failure:
        require_multipart(app)
    message = str(failure.value)
    assert "python-multipart" in message
    assert "pip install -r requirements.txt" in message
    assert "/datasets" in message


def test_with_the_package_present_start_up_is_allowed():
    app = create_app()
    require_multipart(app)  # must not raise
