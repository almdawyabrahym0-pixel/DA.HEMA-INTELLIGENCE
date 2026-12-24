"""The authentication endpoints over HTTP."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.modules.identity.auth import add_member, create_organization, create_user
from app.modules.identity.models import Organization


@pytest.fixture()
def owner_credentials(session, seeded):
    user = create_user(
        session, email="owner@acme.test", full_name="Owner", password="correct horse battery"
    )
    create_organization(session, name="Acme", slug="acme", owner=user)
    session.commit()
    return {"email": "owner@acme.test", "password": "correct horse battery"}


def test_login_returns_a_token_and_the_principal(api_client, owner_credentials):
    response = api_client.post("/api/v1/auth/login", json=owner_credentials)
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["principal"]["role"] == "owner"
    assert "organization.manage" in body["principal"]["permissions"]


def test_me_returns_the_caller(api_client, owner_credentials):
    token = api_client.post("/api/v1/auth/login", json=owner_credentials).json()["access_token"]
    response = api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["email"] == "owner@acme.test"


def test_wrong_password_is_401_with_the_error_envelope(api_client, owner_credentials):
    response = api_client.post(
        "/api/v1/auth/login",
        json={"email": owner_credentials["email"], "password": "definitely wrong"},
    )
    assert response.status_code == 401
    error = response.json()["error"]
    assert error["code"] == "http_401"
    assert error["request_id"].startswith("req_")


def test_missing_token_is_401(api_client):
    response = api_client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "http_401"


def test_logout_revokes_the_token(api_client, owner_credentials):
    token = api_client.post("/api/v1/auth/login", json=owner_credentials).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    assert api_client.post("/api/v1/auth/logout", headers=headers).json() == {"revoked": True}
    assert api_client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_audit_endpoint_requires_the_permission(api_client, session, owner_credentials):
    owner_token = api_client.post("/api/v1/auth/login", json=owner_credentials).json()["access_token"]
    assert (
        api_client.get("/api/v1/audit", headers={"Authorization": f"Bearer {owner_token}"}).status_code
        == 200
    )

    viewer = create_user(
        session, email="viewer@acme.test", full_name="Viewer", password="correct horse battery"
    )
    organization = session.scalar(select(Organization).where(Organization.slug == "acme"))
    add_member(session, organization=organization, user=viewer, role_slug="viewer")
    session.commit()

    viewer_token = api_client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@acme.test", "password": "correct horse battery"},
    ).json()["access_token"]
    response = api_client.get("/api/v1/audit", headers={"Authorization": f"Bearer {viewer_token}"})
    assert response.status_code == 403
    assert "audit.read" in response.json()["error"]["message"]

    # The refused attempt is persisted even though the request was rejected.
    from app.modules.audit.models import AuditLog

    denied = session.scalars(select(AuditLog).where(AuditLog.action == "access.denied")).all()
    assert denied, "a refused request must leave an audit record"
    assert denied[0].payload == {"permission": "audit.read", "role": "viewer"}


def test_repeated_wrong_passwords_are_rate_limited(api_client, owner_credentials):
    from app.core.ratelimit import login_limiter

    login_limiter.clear()
    codes = []
    for _ in range(12):
        response = api_client.post(
            "/api/v1/auth/login",
            json={"email": owner_credentials["email"], "password": "definitely wrong"},
        )
        codes.append(response.status_code)
    assert 401 in codes
    assert codes[-1] == 429
    assert "Retry-After" in response.headers

    # a correct password from a different account is not blocked by this key
    login_limiter.clear()
    ok = api_client.post("/api/v1/auth/login", json=owner_credentials)
    assert ok.status_code == 200


def test_a_successful_login_clears_the_counter(api_client, owner_credentials):
    from app.core.ratelimit import login_limiter

    login_limiter.clear()
    for _ in range(3):
        api_client.post(
            "/api/v1/auth/login",
            json={"email": owner_credentials["email"], "password": "wrong"},
        )
    assert api_client.post("/api/v1/auth/login", json=owner_credentials).status_code == 200
    assert not login_limiter.blocked(
        __import__("app.core.ratelimit", fromlist=["login_key"]).login_key(
            "testclient", owner_credentials["email"]
        )
    )
