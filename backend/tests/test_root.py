"""The service identity endpoint."""

from __future__ import annotations


def test_root_reports_product_identity(client, settings):
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["product"] == "DA.HEMA Intelligence"
    assert body["tagline"] == "Turn Business Data Into Smarter Decisions."
    assert body["category"] == "Decision Intelligence Operating System"


def test_root_version_matches_settings(client, settings):
    assert client.get("/").json()["version"] == settings.version


def test_root_advertises_health_docs_and_api(client, settings):
    body = client.get("/").json()
    assert body["health"] == "/health"
    assert body["docs"] == "/docs"
    assert body["api"] == settings.api_v1_prefix
    assert body["phase"].startswith("0")


def test_root_states_the_current_phase(client):
    assert "foundation" in client.get("/").json()["phase"]
