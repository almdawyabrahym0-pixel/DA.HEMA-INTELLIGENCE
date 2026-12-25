"""Webhooks: registered per organisation, signed, and recorded either way.

The rules: only a known event can be subscribed to, only http(s) URLs are
accepted, a delivery is signed with the webhook's own secret, a failing
receiver does not stop the action that caused the event, and every attempt is
recorded with what came back.
"""

from __future__ import annotations

import hashlib
import hmac
import json

import pytest

from app.modules.identity.auth import create_organization, create_user
from sqlalchemy import select

from app.modules.webhooks import service as webhooks
from app.modules.webhooks.models import Webhook


def _login(api_client, email: str, password: str) -> dict:
    response = api_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(session, email="hook@data.test", full_name="Hook Owner", password="correct horse battery")
    create_organization(session, name="Hook Co", slug="hook-co", owner=user)
    session.commit()
    return _login(api_client, "hook@data.test", "correct horse battery")


def test_a_webhook_is_registered_with_its_secret_shown_once(api_client, owner_headers):
    response = api_client.post(
        "/api/v1/webhooks",
        headers=owner_headers,
        json={"url": "https://receiver.example/hook", "events": ["decision.approved"]},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["webhook"]["url"] == "https://receiver.example/hook"
    assert body["secret"]
    listed = api_client.get("/api/v1/webhooks", headers=owner_headers).json()
    assert len(listed) == 1
    assert "secret" not in listed[0]
    assert body["secret"] not in json.dumps(listed)


def test_an_unknown_event_is_refused(api_client, owner_headers):
    response = api_client.post(
        "/api/v1/webhooks",
        headers=owner_headers,
        json={"url": "https://receiver.example/hook", "events": ["everything.happened"]},
    )
    assert response.status_code == 400
    assert "Unknown event" in response.text


def test_a_url_that_is_not_http_is_refused(api_client, owner_headers):
    response = api_client.post(
        "/api/v1/webhooks",
        headers=owner_headers,
        json={"url": "ftp://receiver.example/hook", "events": ["decision.approved"]},
    )
    assert response.status_code == 400
    assert "http" in response.text


def test_a_delivery_is_signed_with_the_webhooks_own_secret(api_client, owner_headers, session):
    created = api_client.post(
        "/api/v1/webhooks",
        headers=owner_headers,
        json={"url": "https://receiver.example/hook", "events": ["decision.approved"]},
    ).json()
    seen = {}

    def sender(url, body, headers):
        seen["url"] = url
        seen["body"] = body
        seen["headers"] = headers
        return 200, None

    organization_id = session.scalars(select(Webhook)).first().organization_id
    records = webhooks.dispatch(
        session, organization_id, "decision.approved", {"id": "abc"}, sender=sender
    )
    assert len(records) == 1
    assert seen["url"] == "https://receiver.example/hook"
    expected = "sha256=" + hmac.new(
        created["secret"].encode(), seen["body"], hashlib.sha256
    ).hexdigest()
    assert seen["headers"]["X-DAHEMA-Signature"] == expected
    assert seen["headers"]["X-DAHEMA-Event"] == "decision.approved"
    assert records[0].status_code == 200
    assert records[0].delivered_at is not None


def test_an_event_nobody_subscribed_to_is_not_sent(api_client, owner_headers, session):
    api_client.post(
        "/api/v1/webhooks",
        headers=owner_headers,
        json={"url": "https://receiver.example/hook", "events": ["decision.approved"]},
    )
    calls = []

    def sender(url, body, headers):
        calls.append(url)
        return 200, None

    organization_id = session.scalars(select(Webhook)).first().organization_id
    records = webhooks.dispatch(session, organization_id, "alert.raised", {}, sender=sender)
    assert records == []
    assert calls == []


def test_a_receiver_that_fails_does_not_stop_the_caller(api_client, owner_headers, session):
    created = api_client.post(
        "/api/v1/webhooks",
        headers=owner_headers,
        json={"url": "https://receiver.example/hook", "events": ["decision.approved"]},
    ).json()

    def sender(url, body, headers):
        raise OSError("connection refused")

    organization_id = session.scalars(select(Webhook)).first().organization_id
    records = webhooks.dispatch(session, organization_id, "decision.approved", {}, sender=sender)
    assert len(records) == 1
    assert records[0].delivered_at is None
    assert "connection refused" in (records[0].error or "")
    listed = api_client.get(
        "/api/v1/webhooks/%s/deliveries" % created["webhook"]["id"], headers=owner_headers
    )
    assert listed.status_code == 200, listed.text
    assert listed.json()[0]["error"].startswith("connection refused")


def test_a_deleted_webhook_stops_receiving(api_client, owner_headers, session):
    created = api_client.post(
        "/api/v1/webhooks",
        headers=owner_headers,
        json={"url": "https://receiver.example/hook", "events": ["decision.approved"]},
    ).json()
    me = api_client.get("/api/v1/members", headers=owner_headers).json()[0]
    api_client.delete("/api/v1/webhooks/%s" % created["webhook"]["id"], headers=owner_headers)
    calls = []

    def sender(url, body, headers):
        calls.append(url)
        return 200, None

    from app.modules.identity.models import Membership, User

    organization_id = session.scalars(
        select(Membership.organization_id).where(Membership.user_id == __import__("uuid").UUID(me["user_id"]))
    ).first()
    assert webhooks.dispatch(session, organization_id, "decision.approved", {}, sender=sender) == []
    assert calls == []


def test_a_webhook_inside_the_network_is_refused(api_client, owner_headers):
    """A delivery record must not become a way to read internal addresses."""
    for url in (
        "http://127.0.0.1:8000/admin",
        "http://localhost:5432/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/hook",
        "http://192.168.1.10/hook",
    ):
        response = api_client.post(
            "/api/v1/webhooks",
            headers=owner_headers,
            json={"url": url, "events": ["decision.approved"]},
        )
        assert response.status_code == 400, url + " was accepted"
        assert "inside the network" in response.text


def test_a_public_address_is_still_accepted(api_client, owner_headers):
    response = api_client.post(
        "/api/v1/webhooks",
        headers=owner_headers,
        json={"url": "https://93.184.216.34/hook", "events": ["decision.approved"]},
    )
    assert response.status_code == 201, response.text
