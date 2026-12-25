"""Self-service sign-up: a visitor becomes the owner of their own organisation.

The promises under test: the account works immediately, an address cannot be
registered twice, a new organisation sees none of the existing data, and one
client cannot mass-create accounts.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.modules.identity.auth import create_organization, create_user
from app.modules.identity.models import Membership, Organization, User


def _signup(api_client, email="nour@example.com", name="Nour Hassan", password="a long passphrase"):
    return api_client.post(
        "/api/v1/auth/signup",
        json={"full_name": name, "email": email, "password": password},
    )


def test_signup_creates_the_account_and_uses_it_immediately(api_client, session, seeded):
    session.commit()  # persist the seeded roles and release the write lock
    response = _signup(api_client)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["principal"]["role"] == "owner"
    assert body["principal"]["email"] == "nour@example.com"
    token = body["access_token"]

    me = api_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + token})
    assert me.status_code == 200
    assert me.json()["email"] == "nour@example.com"

    session.expire_all()
    user = session.scalar(select(User).where(User.email == "nour@example.com"))
    assert user is not None
    membership = session.scalar(select(Membership).where(Membership.user_id == user.id))
    assert membership is not None
    organization = session.get(Organization, membership.organization_id)
    assert organization is not None
    assert organization.slug


def test_a_second_signup_with_the_same_address_is_refused(api_client, session, seeded):
    session.commit()
    assert _signup(api_client).status_code == 201
    again = _signup(api_client, name="Someone Else")
    assert again.status_code == 409
    assert again.json()["error"]["message"]
    session.expire_all()
    users = session.scalars(select(User).where(User.email == "nour@example.com")).all()
    assert len(users) == 1


def test_a_short_password_is_refused_before_anything_is_created(api_client, session, seeded):
    session.commit()
    response = _signup(api_client, email="short@example.com", password="short")
    assert response.status_code == 422
    assert session.scalar(select(User).where(User.email == "short@example.com")) is None


def test_a_new_account_sees_none_of_the_existing_data(api_client, session, seeded):
    session.commit()
    # An organisation that already exists, with a decision in it.
    existing_user = create_user(
        session, email="existing@acme.test", full_name="Existing", password="correct horse battery"
    )
    create_organization(session, name="Existing Co", slug="existing-co", owner=existing_user)
    session.commit()
    login = api_client.post(
        "/api/v1/auth/login",
        json={"email": "existing@acme.test", "password": "correct horse battery"},
    )
    assert login.status_code == 200
    existing_headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    made = api_client.post(
        "/api/v1/decisions",
        headers=existing_headers,
        json={"kind": "restock", "title": "Reorder A", "summary": "Stock runs out.", "payload": {}},
    )
    assert made.status_code == 201, made.text
    assert api_client.get("/api/v1/decisions", headers=existing_headers).json() != []

    # The new account, in its own organisation.
    signup = _signup(api_client, email="fresh@example.com", name="Fresh Person")
    assert signup.status_code == 201
    fresh_headers = {"Authorization": "Bearer " + signup.json()["access_token"]}

    assert api_client.get("/api/v1/decisions", headers=fresh_headers).json() == []
    assert api_client.get("/api/v1/data/datasets", headers=fresh_headers).json()["count"] == 0
    members = api_client.get("/api/v1/members", headers=fresh_headers).json()
    assert len(members) == 1


def test_signups_from_one_address_are_rate_limited(api_client, session, seeded):
    session.commit()
    statuses = []
    for index in range(11):
        response = _signup(api_client, email="burst@example.com", name=f"Burst {index}")
        statuses.append(response.status_code)
    assert statuses[0] == 201
    assert statuses[-1] == 429
    assert 409 in statuses  # the duplicates in between were refused, not created


def test_the_signup_page_is_served_and_wired(api_client):
    page = api_client.get("/signup")
    assert page.status_code == 200
    html = page.text
    assert 'data-i18n="signup.title"' in html
    assert "/assets/lang.js" in html
    assert "/assets/signup.js" in html
    assert 'href="/login"' in html


def test_login_and_signup_link_to_each_other(api_client):
    login = api_client.get("/login")
    assert login.status_code == 200
    assert 'href="/signup"' in login.text
    signup = api_client.get("/signup")
    assert 'href="/login"' in signup.text


def test_the_signup_page_is_translated_into_arabic(api_client):
    script = api_client.get("/assets/i18n.js")
    assert script.status_code == 200
    body = script.text
    for key in ("signup.title", "signup.name", "signup.password", "signup.submit", "signup.have"):
        assert '"%s"' % key in body
    assert "اعمل حساب" in body


def test_the_signup_name_field_is_styled_like_the_other_fields(api_client):
    """A text input in the auth card must not fall back to the browser's white box."""

    css = api_client.get("/assets/styles.css")
    assert css.status_code == 200
    assert '.auth-card input[type="text"]' in css.text
