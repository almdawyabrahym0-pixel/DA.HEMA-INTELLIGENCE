"""Notifying the people who can approve a decision.

The rules: proposing notifies every role that holds decision.approve and
nobody else; a notification exists even when no transport is configured, and
keeps its text so it can still be sent by hand; reading it is recorded.
"""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user
from app.modules.identity.models import Membership, Role


def _login(api_client, email: str, password: str) -> dict:
    response = api_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def org_with_people(api_client, session, seeded):
    owner = create_user(session, email="own@notify.test", full_name="Owner", password="correct horse battery")
    organization = create_organization(session, name="Notify Co", slug="notify-co", owner=owner)
    viewer = create_user(session, email="view@notify.test", full_name="Viewer", password="correct horse battery")
    executive = create_user(session, email="exec@notify.test", full_name="Executive", password="correct horse battery")
    session.flush()
    for user, slug in ((viewer, "viewer"), (executive, "executive")):
        role = session.query(Role).filter(Role.slug == slug, Role.organization_id.is_(None)).one()
        session.add(
            Membership(organization_id=organization.id, user_id=user.id, role_id=role.id)
        )
    session.commit()
    return {
        "owner": _login(api_client, "own@notify.test", "correct horse battery"),
        "viewer": _login(api_client, "view@notify.test", "correct horse battery"),
    }


@pytest.fixture()
def decision(api_client, org_with_people):
    response = api_client.post(
        "/api/v1/decisions",
        headers=org_with_people["owner"],
        json={
            "kind": "restock",
            "title": "Reorder item A",
            "summary": "Stock will run out in 6 days.",
            "payload": {"quantity": 40},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_proposing_notifies_the_owner_who_can_approve(api_client, org_with_people, decision):
    response = api_client.get("/api/v1/notifications", headers=org_with_people["owner"])
    assert response.status_code == 200, response.text
    notifications = response.json()
    assert len(notifications) == 1
    assert notifications[0]["decision_id"] == decision["id"]
    assert "waiting for your approval" in notifications[0]["subject"]


def test_a_viewer_who_cannot_approve_is_not_notified(api_client, org_with_people, decision):
    response = api_client.get("/api/v1/notifications", headers=org_with_people["viewer"])
    assert response.status_code == 200, response.text
    assert response.json() == []


def test_an_unsent_message_keeps_its_text_and_can_be_downloaded(
    api_client, org_with_people, decision
):
    notifications = api_client.get(
        "/api/v1/notifications", headers=org_with_people["owner"]
    ).json()
    item = notifications[0]
    assert item["status"] == "not_configured"
    assert "not configured" in (item["error"] or "").lower()
    assert decision["title"] in item["body"]
    download = api_client.get(
        "/api/v1/notifications/%s/eml" % item["id"], headers=org_with_people["owner"]
    )
    assert download.status_code == 200, download.text
    assert download.headers["content-type"].startswith("message/rfc822")
    assert b"Subject: A decision is waiting" in download.content


def test_reading_a_notification_is_recorded(api_client, org_with_people, decision):
    item = api_client.get("/api/v1/notifications", headers=org_with_people["owner"]).json()[0]
    response = api_client.post(
        "/api/v1/notifications/%s/read" % item["id"], headers=org_with_people["owner"]
    )
    assert response.status_code == 200, response.text
    assert response.json()["read_at"] is not None
    unread = api_client.get(
        "/api/v1/notifications?unread_only=true", headers=org_with_people["owner"]
    ).json()
    assert unread == []


def test_notifying_again_sends_a_second_message(api_client, org_with_people, decision):
    response = api_client.post(
        "/api/v1/decisions/%s/notify" % decision["id"], headers=org_with_people["owner"]
    )
    assert response.status_code == 200, response.text
    assert response.json()["recipients"] == 2  # the owner and the executive
    assert len(api_client.get("/api/v1/notifications", headers=org_with_people["owner"]).json()) == 2
