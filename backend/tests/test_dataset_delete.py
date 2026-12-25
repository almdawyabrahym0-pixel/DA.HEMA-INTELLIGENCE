"""Phase 3: deleting a dataset — what it states, what it removes, what it records."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.modules.audit.models import AuditLog
from app.modules.decisions.models import Decision
from app.modules.identity.auth import create_organization, create_user
from app.modules.identity.models import Organization

SALES_CSV = (
    "date,sku,region,units,revenue\n"
    "2026-01-05,A-100,Cairo,10,500.5\n"
    "2026-01-20,A-100,Giza,12,610\n"
    "2026-02-03,B-200,Cairo,7,300\n"
    "2026-02-18,B-200,Cairo,,280\n"
)


@pytest.fixture()
def owner(session, seeded):
    user = create_user(
        session, email="owner@delete.test", full_name="Delete Owner", password="correct horse battery"
    )
    create_organization(session, name="Delete Co", slug="delete-co", owner=user)
    session.commit()
    organization = session.scalars(
        select(Organization).where(Organization.slug == "delete-co")
    ).one()
    return {
        "email": "owner@delete.test",
        "password": "correct horse battery",
        "user": user,
        "organization_id": organization.id,
    }


@pytest.fixture()
def owner_headers(api_client, owner):
    response = api_client.post(
        "/api/v1/auth/login",
        json={"email": owner["email"], "password": owner["password"]},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def _upload(api_client, headers, name="January sales"):
    files = {"file": ("sales.csv", SALES_CSV.encode(), "text/csv")}
    return api_client.post(
        "/api/v1/data/datasets", headers=headers, files=files, data={"name": name}
    )


def test_the_impact_says_what_would_be_removed(api_client, owner_headers):
    dataset = _upload(api_client, owner_headers).json()
    impact = api_client.get(
        "/api/v1/data/datasets/%s/impact" % dataset["id"], headers=owner_headers
    )
    assert impact.status_code == 200, impact.text
    body = impact.json()
    assert body["name"] == "January sales"
    assert body["rows"] == 4
    assert body["columns"] == 5
    assert body["import_runs"] == 1
    assert body["permanent"] is True
    assert body["reports"] == 0
    assert body["decisions"] == 0


def test_deleting_removes_the_dataset_and_its_rows(api_client, owner_headers):
    dataset = _upload(api_client, owner_headers).json()
    removed = api_client.delete("/api/v1/data/datasets/%s" % dataset["id"], headers=owner_headers)
    assert removed.status_code == 204, removed.text

    listed = api_client.get("/api/v1/data/datasets", headers=owner_headers).json()
    assert dataset["id"] not in [item["id"] for item in listed["datasets"]]

    gone = api_client.get("/api/v1/data/datasets/%s" % dataset["id"], headers=owner_headers)
    assert gone.status_code == 404

    again = api_client.delete("/api/v1/data/datasets/%s" % dataset["id"], headers=owner_headers)
    assert again.status_code == 404


def test_the_delete_is_recorded_with_what_it_removed(api_client, owner_headers, session):
    dataset = _upload(api_client, owner_headers).json()
    api_client.delete("/api/v1/data/datasets/%s" % dataset["id"], headers=owner_headers)
    entry = session.scalars(
        select(AuditLog).where(AuditLog.action == "dataset.deleted")
    ).first()
    assert entry is not None, "the delete must be in the audit trail"
    assert str(entry.entity_id) == dataset["id"]
    assert entry.payload["rows"] == 4
    assert entry.payload["name"] == "January sales"
    assert entry.actor_user_id is not None


def test_a_decision_survives_and_only_loses_its_link(api_client, owner_headers, session, owner):
    """A decision is a record of what somebody decided: it is kept, unlinked."""

    dataset = _upload(api_client, owner_headers).json()
    import uuid as _uuid

    decision = Decision(
        organization_id=owner["organization_id"],
        dataset_id=_uuid.UUID(dataset["id"]),
        kind="reorder",
        title="Restock A-100",
        summary="A-100 is below its reorder level.",
        payload={"items": 1},
        status="proposed",
    )
    session.add(decision)
    session.commit()
    decision_id = decision.id

    api_client.delete("/api/v1/data/datasets/%s" % dataset["id"], headers=owner_headers)

    session.expire_all()
    kept = session.get(Decision, decision_id)
    assert kept is not None, "the decision record must not disappear with the data"
    assert kept.dataset_id is None


def test_another_organisation_cannot_delete_the_dataset(api_client, owner_headers, session, seeded):
    dataset = _upload(api_client, owner_headers).json()
    other = create_user(
        session, email="other@delete.test", full_name="Other", password="correct horse battery"
    )
    create_organization(session, name="Other Co", slug="other-co", owner=other)
    session.commit()
    login = api_client.post(
        "/api/v1/auth/login",
        json={"email": "other@delete.test", "password": "correct horse battery"},
    )
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}

    refused = api_client.delete("/api/v1/data/datasets/%s" % dataset["id"], headers=headers)
    assert refused.status_code == 404

    still_there = api_client.get("/api/v1/data/datasets/%s" % dataset["id"], headers=owner_headers)
    assert still_there.status_code == 200
