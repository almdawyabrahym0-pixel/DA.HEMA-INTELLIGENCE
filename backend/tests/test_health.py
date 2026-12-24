"""Liveness and readiness probes."""

from __future__ import annotations

from app.api.routes import health as health_routes


def test_liveness_is_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "dahema-api"}


def test_liveness_survives_a_broken_database(client, monkeypatch):
    def explode(engine):  # pragma: no cover - must never be called
        raise AssertionError("liveness must not touch the database")

    monkeypatch.setattr(health_routes, "check_database", explode)
    assert client.get("/health").status_code == 200


def test_readiness_checks_the_database(client):
    response = client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["components"]["database"] == {"status": "ok", "error": None}


def test_readiness_reports_degraded_when_the_database_fails(client, monkeypatch):
    monkeypatch.setattr(
        health_routes, "check_database", lambda engine: (False, "OperationalError: disk I/O error")
    )
    response = client.get("/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert "disk I/O error" in body["components"]["database"]["error"]


def test_readiness_reports_missing_engine(app):
    from fastapi.testclient import TestClient

    app.state.engine = None
    with TestClient(app) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["components"]["database"]["error"] == "engine not configured"
