"""Phase 3: the overview counts are measured, and a number nobody measured is null."""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user

CSV = (
    "date,sku,region,units,revenue\n"
    "2026-01-05,A-100,Cairo,10,500.5\n"
    "2026-01-20,A-100,Giza,12,610\n"
    "2026-02-03,B-200,Cairo,7,300\n"
)


@pytest.fixture()
def owner(session, seeded):
    user = create_user(
        session, email="owner@overview.test", full_name="Overview Owner", password="correct horse battery"
    )
    create_organization(session, name="Overview Co", slug="overview-co", owner=user)
    session.commit()
    return {"email": "owner@overview.test", "password": "correct horse battery"}


@pytest.fixture()
def headers(api_client, owner):
    response = api_client.post(
        "/api/v1/auth/login", json={"email": owner["email"], "password": owner["password"]}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_an_empty_organisation_gets_zeros_and_one_null(api_client, headers):
    body = api_client.get("/api/v1/overview", headers=headers).json()
    assert body["datasets"] == 0
    assert body["rows"] == 0
    assert body["reports"] == 0
    assert body["decisions_pending"] == 0
    assert body["quality_score"] is None, "nobody measured a score, so it is not zero"
    # setting the account up is audited, so the feed is not empty; nothing
    # was imported, so no data entry is in it.
    assert not [
        e for e in body["activity"] if e["entity_type"] in {"dataset", "report", "decision"}
    ]
    assert body["health"]["database"] is True


def test_the_counts_follow_what_was_imported(api_client, headers):
    upload = api_client.post(
        "/api/v1/data/datasets",
        headers=headers,
        files={"file": ("sales.csv", CSV.encode(), "text/csv")},
        data={"name": "Overview sales"},
    )
    assert upload.status_code == 201, upload.text
    body = api_client.get("/api/v1/overview", headers=headers).json()
    assert body["datasets"] == 1
    assert body["rows"] == 3
    assert body["quality_score"] is not None
    assert body["datasets_with_dates"] == 1
    assert body["activity"], "the import should show up in recent activity"


def test_the_overview_needs_a_session(api_client):
    api_client.cookies.clear()
    response = api_client.get("/api/v1/overview")
    assert response.status_code == 401


def test_the_status_line_can_state_the_engine_and_its_durability(api_client, headers):
    """The overview health block carries what the status line prints.

    It used to print the deployment's environment name, which on the hosted
    service still said "local" - a production site describing itself as a test
    box. The engine that answered and whether its storage survives a deploy are
    facts about this instance, so they travel with the response.
    """

    body = api_client.get("/api/v1/overview", headers=headers).json()
    health = body["health"]
    assert health["database"] is True
    assert health["engine"]
    assert health["persistent"] in (True, False)
