"""Invitations: create, preview, accept, revoke, and the isolation between organisations."""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user


def _login(api_client, email: str, password: str) -> dict[str, str]:
    response = api_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def owner(api_client, session, seeded):
    user = create_user(session, email="inviter@data.test", full_name="Inviter", password="inviter horse battery")
    create_organization(session, name="Invite Co", slug="invite-co", owner=user)
    session.commit()
    return _login(api_client, "inviter@data.test", "inviter horse battery")


def test_create_returns_a_link_and_the_invitation_is_listed(api_client, owner):
    created = api_client.post(
        "/api/v1/invitations", headers=owner, json={"email": "new.person@data.test", "role": "analyst"}
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["email"] == "new.person@data.test"
    assert "/invite/" in body["link"]

    listing = api_client.get("/api/v1/invitations", headers=owner).json()
    assert len(listing) == 1
    assert listing[0]["role"] == "analyst"


def test_the_token_is_not_stored_in_the_clear(api_client, owner, session):
    from app.modules.identity.models import Invitation

    token = api_client.post(
        "/api/v1/invitations", headers=owner, json={"email": "hashed@data.test", "role": "viewer"}
    ).json()["link"].split("/invite/")[1]
    stored = session.query(Invitation).filter(Invitation.email == "hashed@data.test").one()
    assert token not in stored.token_hash
    assert len(stored.token_hash) == 64


def test_preview_is_public_and_names_the_organisation(api_client, owner):
    token = api_client.post(
        "/api/v1/invitations", headers=owner, json={"email": "preview@data.test", "role": "viewer"}
    ).json()["link"].split("/invite/")[1]
    api_client.cookies.clear()
    preview = api_client.get(f"/api/v1/invitations/{token}/preview")
    assert preview.status_code == 200
    assert preview.json()["organization"] == "Invite Co"
    assert preview.json()["email"] == "preview@data.test"


def test_accepting_creates_the_account_and_signs_in(api_client, owner):
    token = api_client.post(
        "/api/v1/invitations", headers=owner, json={"email": "joiner@data.test", "role": "analyst"}
    ).json()["link"].split("/invite/")[1]
    api_client.cookies.clear()
    accepted = api_client.post(
        f"/api/v1/invitations/{token}/accept",
        json={"full_name": "Joiner Person", "password": "a long enough password"},
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["role"] == "analyst"
    assert accepted.json()["organization"] == "Invite Co"
    accepted_organization_id = api_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {accepted.json()['access_token']}"}
    ).json()["organization_id"]

    # the new account can sign in on its own
    api_client.cookies.clear()
    headers = _login(api_client, "joiner@data.test", "a long enough password")
    me = api_client.get("/api/v1/auth/me", headers=headers).json()
    assert me["email"] == "joiner@data.test"
    assert me["organization_id"] == accepted_organization_id


def test_a_used_invitation_cannot_be_used_twice(api_client, owner):
    token = api_client.post(
        "/api/v1/invitations", headers=owner, json={"email": "twice@data.test", "role": "viewer"}
    ).json()["link"].split("/invite/")[1]
    api_client.cookies.clear()
    first = api_client.post(
        f"/api/v1/invitations/{token}/accept",
        json={"full_name": "Twice", "password": "a long enough password"},
    )
    assert first.status_code == 200
    second = api_client.post(
        f"/api/v1/invitations/{token}/accept",
        json={"full_name": "Twice", "password": "a long enough password"},
    )
    assert second.status_code == 400
    assert "already" in second.text.lower()


def test_an_unknown_token_is_a_404(api_client):
    assert api_client.get("/api/v1/invitations/not-a-real-token/preview").status_code == 404


def test_invitations_are_scoped_to_the_organisation(api_client, owner, session, seeded):
    api_client.post(
        "/api/v1/invitations", headers=owner, json={"email": "scoped@data.test", "role": "viewer"}
    )
    other = create_user(session, email="outsider@invite.test", full_name="Out", password="another horse battery")
    create_organization(session, name="Other Invite Co", slug="other-invite-co", owner=other)
    session.commit()
    headers = _login(api_client, "outsider@invite.test", "another horse battery")
    assert api_client.get("/api/v1/invitations", headers=headers).json() == []


def test_creating_an_invitation_for_an_existing_member_is_refused(api_client, owner):
    response = api_client.post(
        "/api/v1/invitations", headers=owner, json={"email": "inviter@data.test", "role": "viewer"}
    )
    assert response.status_code == 400
    assert "already a member" in response.text.lower()


def test_the_invitation_page_is_served(api_client):
    response = api_client.get("/invite/some-token")
    assert response.status_code == 200
    assert "Accept invitation" in response.text


def test_the_invitation_link_is_absolute_on_a_public_host(api_client, owner):
    created = api_client.post(
        "/api/v1/invitations", headers=owner, json={"email": "absolute@data.test", "role": "viewer"}
    )
    assert created.status_code == 201, created.text
    link = created.json()["link"]
    # the test client's base URL stands in for the public address
    assert link.startswith("http://testserver/invite/")
