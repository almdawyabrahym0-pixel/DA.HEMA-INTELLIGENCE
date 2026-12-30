"""Session lifetime, rotation and the password change that closes them.

The session row is the only thing that can be revoked, so these tests work on
rows rather than on the cookie: what matters is that an old token stops opening
anything and that a password change does not leave a signed-in browser behind.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.modules.identity.auth import create_organization, create_user
from app.modules.identity.models import UserSession


@pytest.fixture()
def account(api_client, session, seeded):
    user = create_user(
        session, email="session@acme.test", full_name="Session", password="correct horse battery"
    )
    create_organization(session, name="Session Co", slug="session-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login",
        json={"email": "session@acme.test", "password": "correct horse battery"},
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"email": "session@acme.test", "password": "correct horse battery", "token": token}


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_refresh_replaces_the_token_and_the_old_one_stops_working(api_client, account):
    fresh = api_client.post("/api/v1/auth/refresh", headers=_headers(account["token"]))
    assert fresh.status_code == 200, fresh.text
    new_token = fresh.json()["access_token"]
    assert new_token != account["token"]

    assert api_client.get("/api/v1/auth/me", headers=_headers(new_token)).status_code == 200
    assert api_client.get("/api/v1/auth/me", headers=_headers(account["token"])).status_code == 401


def test_an_unused_session_closes_after_the_idle_timeout(api_client, session, account):
    row = session.query(UserSession).order_by(UserSession.created_at.desc()).first()
    row.last_used_at = datetime.now(timezone.utc) - timedelta(minutes=121)
    session.commit()

    response = api_client.get("/api/v1/auth/me", headers=_headers(account["token"]))
    assert response.status_code == 401
    session.expire_all()
    row = session.query(UserSession).order_by(UserSession.created_at.desc()).first()
    assert row.revoked_at is not None


def test_using_a_session_records_when_it_was_used(api_client, session, account):
    row = session.query(UserSession).order_by(UserSession.created_at.desc()).first()
    row.last_used_at = datetime.now(timezone.utc) - timedelta(minutes=30)
    session.commit()

    assert api_client.get("/api/v1/auth/me", headers=_headers(account["token"])).status_code == 200
    session.expire_all()
    row = session.query(UserSession).order_by(UserSession.created_at.desc()).first()
    assert datetime.now(timezone.utc) - row.last_used_at.replace(tzinfo=timezone.utc) < timedelta(minutes=1)


def test_changing_the_password_closes_every_session_and_opens_one(api_client, session, account):
    # A second signed-in device.
    other = api_client.post(
        "/api/v1/auth/login",
        json={"email": account["email"], "password": account["password"]},
    ).json()["access_token"]

    changed = api_client.post(
        "/api/v1/auth/password-change",
        headers=_headers(account["token"]),
        json={"current_password": account["password"], "new_password": "a much longer password"},
    )
    assert changed.status_code == 200, changed.text
    body = changed.json()
    assert body["sessions_revoked"] >= 1

    # The other device is out, and so is the token that asked for the change.
    assert api_client.get("/api/v1/auth/me", headers=_headers(other)).status_code == 401
    assert api_client.get("/api/v1/auth/me", headers=_headers(account["token"])).status_code == 401
    # The response carries the session the person keeps.
    assert api_client.get("/api/v1/auth/me", headers=_headers(body["access_token"])).status_code == 200
    # The old password no longer signs in; the new one does.
    assert (
        api_client.post(
            "/api/v1/auth/login", json={"email": account["email"], "password": account["password"]}
        ).status_code
        == 401
    )
    assert (
        api_client.post(
            "/api/v1/auth/login",
            json={"email": account["email"], "password": "a much longer password"},
        ).status_code
        == 200
    )


def test_a_wrong_current_password_changes_nothing(api_client, account):
    response = api_client.post(
        "/api/v1/auth/password-change",
        headers=_headers(account["token"]),
        json={"current_password": "not the password", "new_password": "a much longer password"},
    )
    assert response.status_code == 400
    assert api_client.get("/api/v1/auth/me", headers=_headers(account["token"])).status_code == 200


def test_the_caller_can_list_and_close_their_own_sessions(api_client, account):
    api_client.post(
        "/api/v1/auth/login",
        json={"email": account["email"], "password": account["password"]},
    )
    listing = api_client.get("/api/v1/auth/sessions", headers=_headers(account["token"]))
    assert listing.status_code == 200
    rows = listing.json()
    assert len(rows) >= 2
    assert sum(1 for row in rows if row["current"]) == 1

    other = next(row for row in rows if not row["current"])
    closed = api_client.delete(
        f"/api/v1/auth/sessions/{other['id']}", headers=_headers(account["token"])
    )
    assert closed.status_code == 204
    remaining = api_client.get("/api/v1/auth/sessions", headers=_headers(account["token"])).json()
    assert [row["id"] for row in remaining] == [row["id"] for row in remaining if row["id"] != other["id"]]


def test_another_persons_session_cannot_be_closed(api_client, session, account):
    stranger = create_user(
        session, email="stranger@acme.test", full_name="Stranger", password="correct horse battery"
    )
    create_organization(session, name="Stranger Co", slug="stranger-co", owner=stranger)
    session.commit()
    token = api_client.post(
        "/api/v1/auth/login",
        json={"email": "stranger@acme.test", "password": "correct horse battery"},
    ).json()["access_token"]
    stranger_session = (
        session.query(UserSession)
        .filter(UserSession.user_id == stranger.id)
        .order_by(UserSession.created_at.desc())
        .first()
    )

    response = api_client.delete(
        f"/api/v1/auth/sessions/{stranger_session.id}", headers=_headers(account["token"])
    )
    assert response.status_code == 404
