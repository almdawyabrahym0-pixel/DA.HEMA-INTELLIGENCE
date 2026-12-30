"""A proposal that nobody decides does not wait for ever.

An approval is an approval of the numbers the approver saw. Those numbers go
stale, so a proposal carries a review window, and what is past it is closed as
expired rather than left in the list where it looks like work still to do.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.modules.decisions.models import Decision
from app.modules.identity.auth import create_organization, create_user


@pytest.fixture()
def owner(api_client, session, seeded):
    user = create_user(
        session, email="decider@acme.test", full_name="Decider", password="correct horse battery"
    )
    create_organization(session, name="Decide Co", slug="decide-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login",
        json={"email": "decider@acme.test", "password": "correct horse battery"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def _propose(api_client, headers, title="Reorder coffee"):
    response = api_client.post(
        "/api/v1/decisions",
        headers=headers,
        json={
            "kind": "restock",
            "title": title,
            "summary": "Stock covers three days.",
            "payload": {"items": [{"sku": "COF-1", "quantity": 12}]},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_a_new_proposal_carries_its_review_window(api_client, owner):
    body = _propose(api_client, owner)
    assert body["expires_at"], "a proposal says when it stops being worth deciding"


def test_a_proposal_past_its_window_is_closed_and_cannot_be_approved(
    api_client, session, owner
):
    body = _propose(api_client, owner)
    row = session.get(Decision, __import__("uuid").UUID(body["id"]))
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    session.commit()

    # Reading the list closes it, so the page never shows a dead proposal.
    listing = api_client.get("/api/v1/decisions", headers=owner).json()
    assert [item["status"] for item in listing if item["id"] == body["id"]] == ["expired"]

    approve = api_client.post(f"/api/v1/decisions/{body['id']}/approve", headers=owner, json={})
    # A decided-once rule and an expired proposal are both conflicts.
    assert approve.status_code == 409
    assert "expired" in approve.json()["error"]["message"]


def test_the_sweep_can_be_run_on_its_own(api_client, session, owner):
    body = _propose(api_client, owner, title="Reorder tea")
    row = session.get(Decision, __import__("uuid").UUID(body["id"]))
    row.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
    session.commit()

    swept = api_client.post("/api/v1/decisions/expire", headers=owner)
    assert swept.status_code == 200
    assert body["id"] in swept.json()["ids"]

    # Running it twice closes nothing the second time.
    assert api_client.post("/api/v1/decisions/expire", headers=owner).json()["expired"] == 0


def test_an_approved_decision_is_never_expired(api_client, session, owner):
    body = _propose(api_client, owner, title="Reorder water")
    assert api_client.post(
        f"/api/v1/decisions/{body['id']}/approve", headers=owner, json={}
    ).status_code == 200

    row = session.get(Decision, __import__("uuid").UUID(body["id"]))
    row.expires_at = datetime.now(timezone.utc) - timedelta(days=30)
    session.commit()

    api_client.post("/api/v1/decisions/expire", headers=owner)
    session.expire_all()
    row = session.get(Decision, __import__("uuid").UUID(body["id"]))
    assert row.status == "approved"


def test_a_proposal_with_no_window_is_left_alone(api_client, session, owner):
    body = _propose(api_client, owner, title="Reorder cups")
    row = session.get(Decision, __import__("uuid").UUID(body["id"]))
    row.expires_at = None
    session.commit()

    api_client.post("/api/v1/decisions/expire", headers=owner)
    session.expire_all()
    assert session.get(Decision, __import__("uuid").UUID(body["id"])).status == "proposed"
