"""Decisions after approval: an owner, execution states, an outcome, and revisions.

The rules: a rejected decision cannot be assigned or started, only an approved
one can start, completing needs an outcome rather than a silent close, and a
proposal that has been approved can no longer be revised underneath the person
who approved it.
"""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(
        session, email="exec@data.test", full_name="Exec", password="correct horse battery"
    )
    create_organization(session, name="Exec Co", slug="exec-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "exec@data.test", "password": "correct horse battery"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def decision(api_client, owner_headers):
    response = api_client.post(
        "/api/v1/decisions",
        headers=owner_headers,
        json={
            "kind": "restock",
            "title": "Reorder item A",
            "summary": "Stock will run out in 6 days.",
            "payload": {"quantity": 40, "expected_margin": 120},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_a_decision_can_be_assigned_to_a_person(api_client, owner_headers, decision):
    response = api_client.post(
        "/api/v1/decisions/%s/assign" % decision["id"], headers=owner_headers, json={"name": "Mona"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["assigned_to_name"] == "Mona"


def test_a_proposal_cannot_be_started_before_it_is_approved(api_client, owner_headers, decision):
    response = api_client.post("/api/v1/decisions/%s/start" % decision["id"], headers=owner_headers)
    assert response.status_code == 422
    assert "approved" in response.text


def test_the_full_path_from_proposal_to_measured_outcome(api_client, owner_headers, decision):
    api_client.post("/api/v1/decisions/%s/approve" % decision["id"], headers=owner_headers, json={})
    started = api_client.post("/api/v1/decisions/%s/start" % decision["id"], headers=owner_headers)
    assert started.status_code == 200, started.text
    assert started.json()["status"] == "in_progress"

    completed = api_client.post(
        "/api/v1/decisions/%s/complete" % decision["id"],
        headers=owner_headers,
        json={"outcome_value": 118.5, "outcome_note": "Margin came in 1.5 below the estimate."},
    )
    assert completed.status_code == 200, completed.text
    body = completed.json()
    assert body["status"] == "completed"
    assert body["outcome_value"] == 118.5
    assert body["completed_at"]


def test_completing_without_an_outcome_is_refused(api_client, owner_headers, decision):
    api_client.post("/api/v1/decisions/%s/approve" % decision["id"], headers=owner_headers, json={})
    response = api_client.post(
        "/api/v1/decisions/%s/complete" % decision["id"], headers=owner_headers, json={}
    )
    assert response.status_code == 422
    assert "outcome" in response.text


def test_a_rejected_decision_cannot_be_assigned(api_client, owner_headers, decision):
    api_client.post("/api/v1/decisions/%s/reject" % decision["id"], headers=owner_headers, json={})
    response = api_client.post(
        "/api/v1/decisions/%s/assign" % decision["id"], headers=owner_headers, json={"name": "Mona"}
    )
    assert response.status_code == 422


def test_revising_a_proposal_records_what_it_was(api_client, owner_headers, decision):
    response = api_client.post(
        "/api/v1/decisions/%s/revise" % decision["id"],
        headers=owner_headers,
        json={"payload": {"quantity": 60, "expected_margin": 150}, "note": "Demand was understated"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["revision_count"] == 1
    assert response.json()["payload"]["quantity"] == 60

    history = api_client.get(
        "/api/v1/decisions/%s/revisions" % decision["id"], headers=owner_headers
    ).json()
    assert history["count"] == 1
    assert history["revisions"][0]["before"]["payload"]["quantity"] == 40
    assert history["revisions"][0]["after"]["payload"]["quantity"] == 60
    assert history["revisions"][0]["note"] == "Demand was understated"


def test_an_approved_decision_cannot_be_revised(api_client, owner_headers, decision):
    api_client.post("/api/v1/decisions/%s/approve" % decision["id"], headers=owner_headers, json={})
    response = api_client.post(
        "/api/v1/decisions/%s/revise" % decision["id"],
        headers=owner_headers,
        json={"payload": {"quantity": 999}},
    )
    assert response.status_code == 422
    assert "approved" in response.text


def test_revising_with_no_change_is_refused(api_client, owner_headers, decision):
    response = api_client.post(
        "/api/v1/decisions/%s/revise" % decision["id"],
        headers=owner_headers,
        json={"title": decision["title"]},
    )
    assert response.status_code == 422
    assert "nothing" in response.text.lower()


def test_a_decision_can_be_removed_and_says_what_went(api_client, owner_headers, decision):
    """A record nobody can clear is a record that stays wrong forever.

    The orphan a deleted dataset leaves behind has to be removable, the removal
    must take its revisions with it, and the audit entry has to say what was
    removed rather than only that something was.
    """

    decision_id = decision["id"]
    # give it a revision first, so the delete has something to cascade
    api_client.post(
        "/api/v1/decisions/" + decision_id + "/revise",
        headers=owner_headers,
        json={"summary": "Revised summary", "note": "numbers changed"},
    )

    removed = api_client.delete("/api/v1/decisions/" + decision_id, headers=owner_headers)
    assert removed.status_code == 204, removed.text

    gone = api_client.get("/api/v1/decisions/" + decision_id, headers=owner_headers)
    assert gone.status_code == 404

    audit = api_client.get("/api/v1/audit?limit=20", headers=owner_headers).json()
    entries = audit.get("entries") or audit.get("records") or []
    deleted = [e for e in entries if e.get("action") == "decision.deleted"]
    assert deleted, "the removal must be in the audit trail"
    payload = deleted[0].get("payload") or {}
    assert payload.get("title") == "Reorder item A"
    assert payload.get("status")


def test_removing_a_decision_needs_a_session(api_client, decision, owner_headers):
    """The route is behind the approval permission; without a session it is 401."""

    api_client.cookies.clear()
    refused = api_client.delete("/api/v1/decisions/" + decision["id"])
    assert refused.status_code == 401


