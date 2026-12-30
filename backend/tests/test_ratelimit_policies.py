"""Rate limiting on the routes that are worth abusing.

The sign-in limiter has its own tests in ``test_api_auth.py``. This file covers
the policy table that was added around it: the other sensitive routes, the fact
that policies do not share counters, and the shape of the refusal.
"""

from __future__ import annotations

import pytest

from app.core import ratelimit
from app.core.ratelimit import POLICIES, limiter_for
from app.modules.identity.auth import create_organization, create_user


def test_every_policy_is_a_positive_window_and_limit():
    assert POLICIES, "the policy table cannot be empty"
    for name, policy in POLICIES.items():
        assert policy.name == name
        assert policy.limit >= 1
        assert policy.window_seconds >= 60


def test_each_policy_keeps_its_own_counters():
    login = limiter_for("login")
    reset = limiter_for("password_reset_request")
    assert login is not reset
    for _ in range(POLICIES["password_reset_request"].limit):
        reset.record_failure("testclient::someone@example.com")
    assert reset.blocked("testclient::someone@example.com")
    # Ten failed resets must not lock anybody out of signing in.
    assert not login.blocked("testclient::someone@example.com")


def test_the_key_separates_the_address_the_policy_and_the_subject():
    class FakeClient:
        host = "203.0.113.9"

    class FakeRequest:
        client = FakeClient()

    first = ratelimit.attempt_key(FakeRequest(), "login", "a@example.com")
    second = ratelimit.attempt_key(FakeRequest(), "signup", "a@example.com")
    third = ratelimit.attempt_key(FakeRequest(), "login", "b@example.com")
    assert first != second
    assert first != third
    assert first.startswith("login::203.0.113.9::")


def test_a_refused_request_is_429_with_retry_after(api_client):
    for _ in range(POLICIES["password_reset_request"].limit):
        api_client.post(
            "/api/v1/auth/password-reset/request", json={"email": "nobody@example.com"}
        )
    blocked = api_client.post(
        "/api/v1/auth/password-reset/request", json={"email": "nobody@example.com"}
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1


def test_reset_requests_for_another_address_are_not_blocked(api_client):
    for _ in range(POLICIES["password_reset_request"].limit):
        api_client.post(
            "/api/v1/auth/password-reset/request", json={"email": "first@example.com"}
        )
    other = api_client.post(
        "/api/v1/auth/password-reset/request", json={"email": "second@example.com"}
    )
    assert other.status_code == 202


def test_guessing_reset_tokens_is_limited(api_client):
    limit = POLICIES["password_reset_confirm"].limit
    codes = []
    for index in range(limit + 1):
        response = api_client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": f"not-a-real-token-{index:02d}", "new_password": "another long one"},
        )
        codes.append(response.status_code)
    assert codes[-1] == 429
    assert 400 in codes


def test_the_first_owner_setup_is_limited(api_client, session):
    body = {
        "email": "first@setup.test",
        "full_name": "First Owner",
        "organization": "Setup Co",
        "password": "a long enough password",
    }
    assert api_client.post("/api/v1/setup", json=body).status_code == 201
    codes = [api_client.post("/api/v1/setup", json=body).status_code for _ in range(6)]
    # The route closed after the first account; the limiter closes it harder.
    assert 429 in codes


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(
        session, email="limiter@acme.test", full_name="Limiter", password="correct horse battery"
    )
    create_organization(session, name="Limiter Co", slug="limiter-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login",
        json={"email": "limiter@acme.test", "password": "correct horse battery"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_making_api_keys_in_a_loop_is_limited(api_client, owner_headers):
    limit = POLICIES["api_key_create"].limit
    codes = [
        api_client.post(
            "/api/v1/api-keys", headers=owner_headers, json={"name": f"key-{index}", "scope": "read"}
        ).status_code
        for index in range(limit + 1)
    ]
    assert codes[0] == 201
    assert codes[-1] == 429


def test_inviting_people_in_a_loop_is_limited(api_client, owner_headers):
    limit = POLICIES["member_invite"].limit
    codes = [
        api_client.post(
            "/api/v1/invitations",
            headers=owner_headers,
            json={"email": f"person{index}@acme.test", "role": "viewer"},
        ).status_code
        for index in range(limit + 1)
    ]
    assert codes[0] == 201
    assert codes[-1] == 429


def test_accepting_a_wrong_invitation_token_is_limited(api_client):
    limit = POLICIES["invitation_accept"].limit
    codes = [
        api_client.post(
            f"/api/v1/invitations/not-a-token-{index:02d}/accept",
            json={"full_name": "Nobody", "password": "a long enough password"},
        ).status_code
        for index in range(limit + 1)
    ]
    assert codes[-1] == 429
    assert 400 in codes
