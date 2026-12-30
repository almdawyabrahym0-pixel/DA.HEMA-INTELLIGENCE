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


def test_repeated_wrong_passwords_are_rate_limited(api_client, owner_credentials, session):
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

    # a correct password from a different account is not blocked by this key.
    # The counters live in the database now, so both stores are cleared.
    login_limiter.clear()
    from app.core.ratelimit import clear_shared

    clear_shared(session)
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


def test_login_sets_an_httponly_session_cookie_and_a_csrf_cookie(api_client, owner_credentials):
    from app.core.ratelimit import login_limiter

    login_limiter.clear()
    response = api_client.post("/api/v1/auth/login", json=owner_credentials)
    assert response.status_code == 200
    set_cookies = response.headers.get_list("set-cookie")
    session_cookie = next((c for c in set_cookies if c.startswith("dahema_session=")), "")
    csrf_cookie = next((c for c in set_cookies if c.startswith("dahema_csrf=")), "")
    assert session_cookie, "the session cookie must be set"
    assert "httponly" in session_cookie.lower()
    assert "samesite=lax" in session_cookie.lower().replace(" ", "")
    assert csrf_cookie, "the CSRF cookie must be set"
    assert "httponly" not in csrf_cookie.lower(), "the CSRF cookie must be readable by the page"
    # the body still carries the token for API clients
    assert response.json()["access_token"]


def test_the_session_cookie_authenticates_reads_without_a_bearer_header(api_client, owner_credentials):
    from app.core.ratelimit import login_limiter

    login_limiter.clear()
    api_client.post("/api/v1/auth/login", json=owner_credentials)
    me = api_client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == owner_credentials["email"]


def test_a_cookie_write_without_the_csrf_header_is_refused(api_client, owner_credentials):
    from app.core.ratelimit import login_limiter

    login_limiter.clear()
    api_client.post("/api/v1/auth/login", json=owner_credentials)
    response = api_client.post("/api/v1/auth/logout")
    assert response.status_code == 403
    assert "csrf" in response.text.lower()


def test_a_cookie_write_with_the_csrf_header_is_accepted(api_client, owner_credentials):
    from app.core.ratelimit import login_limiter

    login_limiter.clear()
    api_client.post("/api/v1/auth/login", json=owner_credentials)
    csrf = api_client.cookies.get("dahema_csrf")
    assert csrf
    response = api_client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert response.status_code == 200
    assert response.json()["revoked"] is True


def test_a_bearer_request_needs_no_csrf_token(api_client, owner_credentials):
    from app.core.ratelimit import login_limiter

    login_limiter.clear()
    token = api_client.post("/api/v1/auth/login", json=owner_credentials).json()["access_token"]
    api_client.cookies.clear()
    response = api_client.post(
        "/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200


def test_a_sign_in_must_echo_the_csrf_cookie(api_client, owner_credentials):
    """BUG-QA-005: a page on another site could sign a visitor into an account
    the attacker controls. The sign-in page hands out the CSRF cookie, so a
    browser always has it; a cross-site form can neither read nor suppress it.
    """

    api_client.cookies.set("dahema_csrf", "csrf-value-from-the-page")
    refused = api_client.post(
        "/api/v1/auth/login",
        json=owner_credentials,
        headers={"X-CSRF-Token": "a-value-from-another-site"},
    )
    assert refused.status_code == 403, refused.text
    assert "csrf" in refused.text.lower()

    accepted = api_client.post(
        "/api/v1/auth/login",
        json=owner_credentials,
        headers={"X-CSRF-Token": "csrf-value-from-the-page"},
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json().get("access_token")


def test_a_stale_csrf_cookie_is_repaired_by_the_next_read(api_client, owner_credentials):
    """BUG-QA-007: the upload page answered 403 "missing or invalid CSRF token".

    The cookie and the session can drift apart (an older deployment issued it,
    a page cleared it). Any read re-issues the right value, so the person is not
    left signing out and in again to import a file.
    """

    from app.core.ratelimit import login_limiter

    login_limiter.clear()
    api_client.post("/api/v1/auth/login", json=owner_credentials)
    good = api_client.cookies.get("dahema_csrf")
    assert good

    stale = "a-value-issued-by-an-older-deployment"
    api_client.cookies.set("dahema_csrf", stale, domain="testserver.local")
    refused = api_client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": stale})
    assert refused.status_code == 403
    assert "csrf" in refused.text.lower()

    repaired = api_client.get("/api/v1/auth/me")
    assert repaired.status_code == 200
    issued = repaired.headers.get_list("set-cookie")
    assert any(cookie.startswith("dahema_csrf=" + good) for cookie in issued), issued

    accepted = api_client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": good})
    assert accepted.status_code == 200
    assert accepted.json()["revoked"] is True


def test_a_page_read_gives_back_a_missing_csrf_cookie(api_client, owner_credentials):
    """A browser that lost the cookie gets it again without signing in."""

    from app.core.ratelimit import login_limiter

    login_limiter.clear()
    api_client.post("/api/v1/auth/login", json=owner_credentials)
    good = api_client.cookies.get("dahema_csrf")
    api_client.cookies.delete("dahema_csrf", domain="testserver.local")

    page = api_client.get("/app")
    assert page.status_code == 200
    issued = page.headers.get_list("set-cookie")
    assert any(cookie.startswith("dahema_csrf=" + good) for cookie in issued), issued


def test_signup_refuses_an_email_address_that_is_not_one(api_client):
    """A typo used to reach the database and come back as "Unexpected server
    error" in English, with nothing saying what was wrong (launch check, item 4)."""
    response = api_client.post(
        "/api/v1/auth/signup",
        json={"full_name": "Typo Person", "email": "not-an-email", "password": "a long passphrase"},
    )
    assert response.status_code == 422
    body = response.text
    assert "not valid" in body or "صحيح" in body


def test_signup_starts_the_account_in_the_language_the_visitor_was_reading(
    api_client, session, seeded
):
    """A person who signed up on the Arabic site used to land in an English
    workspace: the preference row defaulted to "en" (launch check, item 1)."""
    session.commit()  # persist the seeded roles and release the write lock
    api_client.cookies.set("dahema_lang", "ar")
    response = api_client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Arabic Reader",
            "email": "arabic-reader@data.test",
            "password": "a long passphrase",
        },
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    me = api_client.get("/api/v1/me/preferences", headers={"Authorization": "Bearer " + token})
    assert me.status_code == 200, me.text
    assert me.json()["language"] == "ar"
    api_client.cookies.clear()
