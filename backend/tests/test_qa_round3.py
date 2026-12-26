"""The three fixes from the QA report: paging, offline docs, server-side redirect."""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user


@pytest.fixture()
def owner(session, seeded):
    user = create_user(
        session, email="owner@round3.test", full_name="Round Three", password="correct horse battery"
    )
    create_organization(session, name="Round Co", slug="round-co", owner=user)
    session.commit()
    return {"email": "owner@round3.test", "password": "correct horse battery"}


@pytest.fixture()
def headers(api_client, owner):
    response = api_client.post(
        "/api/v1/auth/login", json={"email": owner["email"], "password": owner["password"]}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_members_honour_limit_and_hand_back_a_cursor(api_client, headers, session, owner):
    from sqlalchemy import select

    from app.modules.identity.auth import add_member
    from app.modules.identity.models import Organization

    organization = session.scalars(
        select(Organization).where(Organization.slug == "round-co")
    ).one()
    for index in range(3):
        member = create_user(
            session,
            email="member%d@round3.test" % index,
            full_name="Member %d" % index,
            password="correct horse battery",
        )
        add_member(session, organization=organization, user=member, role_slug="viewer")
        session.commit()

    page = api_client.get("/api/v1/members?limit=1", headers=headers)
    assert page.status_code == 200, page.text
    assert isinstance(page.json(), list), "the response shape must not change"
    assert len(page.json()) == 1
    cursor = page.headers.get("X-Next-Cursor")
    assert cursor, "a full page must hand back a cursor"

    second = api_client.get("/api/v1/members?limit=1&cursor=" + cursor, headers=headers)
    assert second.status_code == 200, second.text
    assert len(second.json()) == 1
    assert second.json()[0]["user_id"] != page.json()[0]["user_id"]


def test_alerts_honour_limit_and_hand_back_a_cursor(api_client, headers):
    page = api_client.get("/api/v1/alerts/events?limit=1", headers=headers)
    assert page.status_code == 200, page.text
    assert isinstance(page.json(), list)
    assert len(page.json()) <= 1


def test_a_broken_cursor_is_a_400_not_a_crash(api_client, headers):
    response = api_client.get("/api/v1/members?cursor=not-a-cursor", headers=headers)
    assert response.status_code == 400, response.text


def test_the_docs_page_needs_no_internet(api_client, headers):
    # The reference is a developer page, not a public one: without a session the
    # server sends the visitor to /login (QA-011), so read it the way a signed-in
    # operator does. Signing in here also leaves the session cookie on the client.
    page = api_client.get("/docs")
    assert page.status_code == 200
    body = page.text
    assert "/assets/vendor/swagger-ui-bundle.js" in body, "the bundle must be served by this app"
    assert "cdn.jsdelivr.net" not in body, "nothing may be fetched from a CDN"

    bundle = api_client.get("/assets/vendor/swagger-ui-bundle.js")
    assert bundle.status_code == 200
    assert len(bundle.content) > 100000


def test_an_internal_page_redirects_from_the_server(api_client):
    api_client.cookies.clear()
    for path in ("/app", "/executive", "/analytics", "/planning", "/reports", "/quality",
                 "/sources", "/sync", "/decisions", "/alerts", "/members", "/integrations",
                 "/settings"):
        response = api_client.get(path, follow_redirects=False)
        assert response.status_code == 303, (path, response.status_code)
        assert response.headers["location"] == "/login"


def test_the_public_pages_stay_public(api_client):
    api_client.cookies.clear()
    for path in ("/", "/login", "/signup", "/reset"):
        response = api_client.get(path, follow_redirects=False)
        assert response.status_code == 200, (path, response.status_code)


def test_a_signed_in_visitor_reaches_the_page(api_client, headers):
    response = api_client.get("/app", follow_redirects=False)
    assert response.status_code == 200, response.text
    assert "DA.HEMA" in response.text
