"""API keys: shown once, stored hashed, scoped, and revocable.

The rules: the secret is returned once and never again, a read key carries only
read permissions, no key can approve a decision, a revoked key stops working,
and the list never contains a secret.
"""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user

CSV = b"date,item,units\n2026-01-01,A,3\n"


def _login(api_client, email: str, password: str) -> dict:
    response = api_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(session, email="keys@data.test", full_name="Key Owner", password="correct horse battery")
    create_organization(session, name="Key Co", slug="key-co", owner=user)
    session.commit()
    return _login(api_client, "keys@data.test", "correct horse battery")


def _make(api_client, headers, scope="read", name="Nightly export"):
    response = api_client.post(
        "/api/v1/api-keys", headers=headers, json={"name": name, "scope": scope}
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_a_new_key_is_shown_once_and_listed_without_its_secret(api_client, owner_headers):
    created = _make(api_client, owner_headers)
    assert created["secret"].startswith("dhk_")
    assert "only time" in created["note"]
    listed = api_client.get("/api/v1/api-keys", headers=owner_headers)
    assert listed.status_code == 200, listed.text
    keys = listed.json()
    assert len(keys) == 1
    assert keys[0]["prefix"] == created["key"]["prefix"]
    assert "secret" not in keys[0]
    assert created["secret"] not in listed.text


def test_a_read_key_can_read(api_client, owner_headers):
    created = _make(api_client, owner_headers, scope="read")
    response = api_client.get(
        "/api/v1/decisions", headers={"Authorization": "Bearer " + created["secret"]}
    )
    assert response.status_code == 200, response.text


def test_a_read_key_cannot_write(api_client, owner_headers):
    created = _make(api_client, owner_headers, scope="read")
    response = api_client.post(
        "/api/v1/data/datasets",
        headers={"Authorization": "Bearer " + created["secret"]},
        files={"file": ("a.csv", CSV, "text/csv")},
        data={"name": "Nope"},
    )
    assert response.status_code == 403


def test_a_write_key_can_write(api_client, owner_headers):
    created = _make(api_client, owner_headers, scope="write")
    response = api_client.post(
        "/api/v1/data/datasets",
        headers={"Authorization": "Bearer " + created["secret"]},
        files={"file": ("a.csv", CSV, "text/csv")},
        data={"name": "Allowed"},
    )
    assert response.status_code == 201, response.text


def test_no_key_can_approve_a_decision(api_client, owner_headers):
    created = _make(api_client, owner_headers, scope="write")
    headers = {"Authorization": "Bearer " + created["secret"]}
    proposed = api_client.post(
        "/api/v1/decisions",
        headers=headers,
        json={"kind": "restock", "title": "Reorder", "summary": "s", "payload": {"quantity": 5}},
    )
    assert proposed.status_code == 201, proposed.text
    approval = api_client.post(
        "/api/v1/decisions/%s/approve" % proposed.json()["id"], headers=headers, json={}
    )
    assert approval.status_code == 403


def test_a_revoked_key_stops_working(api_client, owner_headers):
    created = _make(api_client, owner_headers)
    headers = {"Authorization": "Bearer " + created["secret"]}
    assert api_client.get("/api/v1/decisions", headers=headers).status_code == 200
    revoked = api_client.delete(
        "/api/v1/api-keys/%s" % created["key"]["id"], headers=owner_headers
    )
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["revoked_at"] is not None
    assert api_client.get("/api/v1/decisions", headers=headers).status_code == 401


def test_an_unknown_key_is_refused(api_client):
    response = api_client.get(
        "/api/v1/decisions", headers={"Authorization": "Bearer dhk_not_a_real_key"}
    )
    assert response.status_code == 401
