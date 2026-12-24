"""Every failure uses the same error envelope."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_unknown_route_uses_the_error_envelope(client):
    response = client.get("/definitely-not-a-route")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "http_404"
    assert error["request_id"].startswith("req_")


def test_validation_failure_returns_details(app):
    @app.get("/_test/items/{item_id}")
    def read_item(item_id: int):
        return {"item_id": item_id}

    with TestClient(app) as client:
        response = client.get("/_test/items/not-a-number")

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["loc"] == ["path", "item_id"]


def test_unhandled_exception_is_not_leaked(app):
    @app.get("/_test/boom")
    def boom():
        raise RuntimeError("secret internal detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/_test/boom")

    assert response.status_code == 500
    error = response.json()["error"]
    assert error["code"] == "internal_error"
    assert "secret internal detail" not in error["message"]
