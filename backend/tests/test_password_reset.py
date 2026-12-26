"""Self-service password reset: request, confirm, and the rules around both.

Written before the endpoints existed, so each test failed for the right reason
(404) until the feature landed. They stay as the guard against a later change
that quietly makes a token reusable, eternal, or an oracle for which addresses
have accounts.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.modules.identity.auth import (
    create_organization,
    create_user,
    request_password_reset,
)
from app.modules.identity.models import PasswordResetToken

PASSWORD = "correct horse battery"
NEW_PASSWORD = "a brand new passphrase"


@pytest.fixture()
def account(session, seeded):
    user = create_user(
        session, email="owner@acme.test", full_name="Owner", password=PASSWORD
    )
    create_organization(session, name="Acme", slug="acme", owner=user)
    session.commit()
    return user


def _tokens(session):
    return session.scalars(select(PasswordResetToken)).all()


def test_unknown_address_is_accepted_and_creates_no_token(api_client, session, seeded):
    response = api_client.post(
        "/api/v1/auth/password-reset/request", json={"email": "nobody@acme.test"}
    )
    assert response.status_code == 202
    assert response.json()["status"] == "accepted"
    assert _tokens(session) == []


def test_known_address_creates_a_hashed_single_token(api_client, session, account):
    response = api_client.post(
        "/api/v1/auth/password-reset/request", json={"email": "owner@acme.test"}
    )
    assert response.status_code == 202
    body = response.json()
    # The token is never in the response: it travels by mail, once.
    assert "token" not in body
    rows = _tokens(session)
    assert len(rows) == 1
    assert len(rows[0].token_hash) == 64
    assert rows[0].used_at is None


def test_asking_twice_invalidates_the_first_link(session, account):
    first, _ = request_password_reset(session, email="owner@acme.test")
    second, _ = request_password_reset(session, email="owner@acme.test")
    session.commit()
    rows = _tokens(session)
    assert len(rows) == 2
    used = [row for row in rows if row.used_at is not None]
    assert len(used) == 1
    assert first != second


def test_confirm_changes_the_password(api_client, session, account):
    token, _ = request_password_reset(session, email="owner@acme.test")
    session.commit()
    response = api_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": NEW_PASSWORD},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "password_changed"

    old = api_client.post(
        "/api/v1/auth/login", json={"email": "owner@acme.test", "password": PASSWORD}
    )
    assert old.status_code == 401
    new = api_client.post(
        "/api/v1/auth/login", json={"email": "owner@acme.test", "password": NEW_PASSWORD}
    )
    assert new.status_code == 200


def test_a_token_works_only_once(api_client, session, account):
    token, _ = request_password_reset(session, email="owner@acme.test")
    session.commit()
    first = api_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": NEW_PASSWORD},
    )
    assert first.status_code == 200
    second = api_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": "yet another passphrase"},
    )
    assert second.status_code == 400


def test_an_expired_token_is_refused(api_client, session, account):
    token, user_id = request_password_reset(session, email="owner@acme.test")
    row = session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.user_id == user_id)
    )
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": NEW_PASSWORD},
    )
    assert response.status_code == 400
    # The password did not change.
    login = api_client.post(
        "/api/v1/auth/login", json={"email": "owner@acme.test", "password": PASSWORD}
    )
    assert login.status_code == 200


def test_an_unknown_token_is_refused(api_client, session, account):
    response = api_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": "not-a-real-token-value", "new_password": NEW_PASSWORD},
    )
    assert response.status_code == 400


def test_confirm_closes_live_sessions(api_client, session, account):
    before = api_client.post(
        "/api/v1/auth/login", json={"email": "owner@acme.test", "password": PASSWORD}
    ).json()["access_token"]
    token, _ = request_password_reset(session, email="owner@acme.test")
    session.commit()
    api_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": NEW_PASSWORD},
    )
    after = api_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {before}"}
    )
    assert after.status_code == 401


def test_a_short_password_is_refused_before_anything_changes(api_client, session, account):
    token, _ = request_password_reset(session, email="owner@acme.test")
    session.commit()
    response = api_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": "short"},
    )
    assert response.status_code == 422
    login = api_client.post(
        "/api/v1/auth/login", json={"email": "owner@acme.test", "password": PASSWORD}
    )
    assert login.status_code == 200


def test_the_reset_link_prefers_the_configured_public_address():
    from app.api.routes.auth import reset_link

    link = reset_link("http://internal-host:8000/", "abc123", "https://app.example.com")
    assert link == "https://app.example.com/reset?token=abc123"


def test_the_reset_link_falls_back_to_the_request_host():
    from app.api.routes.auth import reset_link

    link = reset_link("https://app.example.com/", "abc123", "")
    assert link == "https://app.example.com/reset?token=abc123"


def test_the_page_says_so_when_no_mail_sender_is_configured(api_client):
    """The form cannot work without a sender, so the page must not show it.

    The decision is made on the server: a visitor on a slow connection, or a
    browser holding an older copy of the page's script, still reads why the
    reset cannot be done here and who to ask.
    """

    response = api_client.get("/reset")
    assert response.status_code == 200
    page = response.text
    form = _form_tag(page, "request-form")
    assert form, "the reset request form is missing from the page"
    # The browser's own "Please fill out this field" is turned off so the page
    # answers instead (final review, item 11).
    assert "novalidate" in form
    assert '<p class="alert error" id="request-nomail"' in page
    assert '<p class="sub hidden" id="request-sub"' in page


def test_the_page_serves_the_form_when_a_sender_exists(api_client, monkeypatch):
    from app.modules.notifications import email as mail

    monkeypatch.setattr(mail, "configured", lambda: True)
    response = api_client.get("/reset")
    assert response.status_code == 200
    page = response.text
    form = _form_tag(page, "request-form")
    assert form, "the reset request form is missing from the page"
    assert "novalidate" in form
    assert 'autocomplete="on"' in form
    assert 'id="request-nomail"' in page
    assert '<p class="alert error hidden" id="request-nomail"' in page


def _form_tag(page: str, form_id: str) -> str:
    """The opening tag of one form, whatever order its attributes come in."""

    match = re.search(r"<form[^>]*id=\"%s\"[^>]*>" % re.escape(form_id), page)
    return match.group(0) if match else ""


def test_the_reset_form_is_hidden_whatever_attributes_it_carries():
    """The served page hides the form when no sender exists, not by script.

    Matching the whole tag once stopped hiding it the day ``novalidate`` was
    added, so the tag is found by its id instead.
    """

    from app.main import _hide_reset_form

    html = '<form novalidate id="request-form" autocomplete="on">'
    assert _hide_reset_form(html) == (
        '<form novalidate id="request-form" autocomplete="on" class="hidden">'
    )
    already = '<form id="request-form" class="hidden">'
    assert _hide_reset_form(already) == already
