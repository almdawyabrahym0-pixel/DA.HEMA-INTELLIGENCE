"""Organisation members: roles and access, with the guards that stop a lockout.

The rules: a member list needs user.read, a change needs user.manage, nobody
changes their own role or suspends themselves, the last active owner cannot be
demoted or suspended, a suspended member cannot sign in, and every change is
audited.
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
def people(api_client, session, seeded):
    owner = create_user(session, email="owner@member.test", full_name="Owner", password="correct horse battery")
    organization = create_organization(session, name="Member Co", slug="member-co", owner=owner)
    analyst = create_user(session, email="analyst@member.test", full_name="Analyst", password="correct horse battery")
    viewer = create_user(session, email="viewer@member.test", full_name="Viewer", password="correct horse battery")
    admin = create_user(session, email="admin@member.test", full_name="Admin", password="correct horse battery")
    session.flush()
    for user, slug in ((analyst, "analyst"), (viewer, "viewer"), (admin, "administrator")):
        role = session.query(Role).filter(Role.slug == slug, Role.organization_id.is_(None)).one()
        session.add(Membership(organization_id=organization.id, user_id=user.id, role_id=role.id, status="active"))
    session.commit()
    return {
        "owner_headers": _login(api_client, "owner@member.test", "correct horse battery"),
        "viewer_headers": _login(api_client, "viewer@member.test", "correct horse battery"),
        "admin_headers": _login(api_client, "admin@member.test", "correct horse battery"),
        "analyst_id": str(analyst.id),
        "viewer_id": str(viewer.id),
        "owner_id": str(owner.id),
    }


def test_the_member_list_shows_roles_and_status(api_client, people):
    response = api_client.get("/api/v1/members", headers=people["owner_headers"])
    assert response.status_code == 200, response.text
    members = response.json()
    assert len(members) == 4
    by_role = {member["role_slug"]: member for member in members}
    assert set(by_role) == {"owner", "analyst", "viewer", "administrator"}
    assert by_role["owner"]["status"] == "active"


def test_a_viewer_cannot_change_a_role(api_client, people):
    response = api_client.patch(
        "/api/v1/members/%s/role" % people["analyst_id"],
        headers=people["viewer_headers"],
        json={"role_slug": "owner"},
    )
    assert response.status_code == 403


def test_a_role_change_takes_effect(api_client, people):
    response = api_client.patch(
        "/api/v1/members/%s/role" % people["analyst_id"],
        headers=people["owner_headers"],
        json={"role_slug": "manager"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["role_slug"] == "manager"
    listed = api_client.get("/api/v1/members", headers=people["owner_headers"]).json()
    analyst = [member for member in listed if member["user_id"] == people["analyst_id"]][0]
    assert analyst["role_slug"] == "manager"


def test_nobody_changes_their_own_role(api_client, people):
    response = api_client.patch(
        "/api/v1/members/%s/role" % people["owner_id"],
        headers=people["owner_headers"],
        json={"role_slug": "viewer"},
    )
    assert response.status_code == 400
    assert "your own role" in response.text


def test_the_last_owner_cannot_be_demoted(api_client, people):
    """An administrator manages users but is not an owner, so this is the real case."""
    response = api_client.patch(
        "/api/v1/members/%s/role" % people["owner_id"],
        headers=people["admin_headers"],
        json={"role_slug": "analyst"},
    )
    assert response.status_code == 400
    assert "last active owner" in response.text


def test_the_last_owner_cannot_be_suspended(api_client, people):
    response = api_client.post(
        "/api/v1/members/%s/suspend" % people["owner_id"], headers=people["admin_headers"]
    )
    assert response.status_code == 400
    assert "last active owner" in response.text


def test_suspending_a_member_stops_them_signing_in(api_client, people):
    suspended = api_client.post(
        "/api/v1/members/%s/suspend" % people["viewer_id"], headers=people["owner_headers"]
    )
    assert suspended.status_code == 200, suspended.text
    assert suspended.json()["status"] == "suspended"
    denied = api_client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@member.test", "password": "correct horse battery"},
    )
    assert denied.status_code in (401, 403)
    reactivated = api_client.post(
        "/api/v1/members/%s/reactivate" % people["viewer_id"], headers=people["owner_headers"]
    )
    assert reactivated.status_code == 200, reactivated.text
    allowed = api_client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@member.test", "password": "correct horse battery"},
    )
    assert allowed.status_code == 200, allowed.text


def test_nobody_suspends_themselves(api_client, people):
    response = api_client.post(
        "/api/v1/members/%s/suspend" % people["owner_id"], headers=people["owner_headers"]
    )
    assert response.status_code == 400
    assert "yourself" in response.text


def test_every_change_is_audited(api_client, people):
    api_client.patch(
        "/api/v1/members/%s/role" % people["analyst_id"],
        headers=people["owner_headers"],
        json={"role_slug": "manager"},
    )
    api_client.post("/api/v1/members/%s/suspend" % people["viewer_id"], headers=people["owner_headers"])
    trail = api_client.get("/api/v1/audit?limit=20", headers=people["owner_headers"])
    assert trail.status_code == 200, trail.text
    actions = [entry["action"] for entry in trail.json().get("entries", trail.json() if isinstance(trail.json(), list) else [])]
    assert "member.role_changed" in actions
    assert "member.suspended" in actions
