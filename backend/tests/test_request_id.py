"""Request correlation."""

from __future__ import annotations


def test_request_id_is_generated(client):
    request_id = client.get("/health").headers["X-Request-ID"]
    assert request_id.startswith("req_")
    assert len(request_id) == 20


def test_inbound_request_id_is_echoed(client):
    response = client.get("/health", headers={"X-Request-ID": "trace-abc-123"})
    assert response.headers["X-Request-ID"] == "trace-abc-123"


def test_request_id_appears_in_the_error_envelope(client):
    response = client.get("/nope", headers={"X-Request-ID": "trace-xyz"})
    assert response.json()["error"]["request_id"] == "trace-xyz"
