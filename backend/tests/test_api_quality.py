"""The quality overview: measured scores, their history and issue categories.

The rule this file protects: a score is only ever the score an import run
recorded, and a dataset that was never run reports no score rather than zero.
"""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user


@pytest.fixture(autouse=True)
def _signed_in_pages(api_client, session):
    """These tests read pages, and pages now need a session (QA-011)."""

    from conftest import sign_in_for_pages

    sign_in_for_pages(api_client, session)



@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(
        session, email="quality@data.test", full_name="Quality Owner", password="correct horse battery"
    )
    create_organization(session, name="Quality Co", slug="quality-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "quality@data.test", "password": "correct horse battery"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


CSV = b"date,item,units,revenue\n2026-01-01,A,3,30\n2026-01-02,B,,50\n2026-01-03,C,5,\n"


def _upload(api_client, headers, name):
    return api_client.post(
        "/api/v1/data/datasets",
        headers=headers,
        files={"file": ("sales.csv", CSV, "text/csv")},
        data={"name": name},
    )


def test_an_empty_organisation_reports_an_empty_list(api_client, owner_headers):
    body = api_client.get("/api/v1/data/quality", headers=owner_headers).json()
    assert body["count"] == 0
    assert body["datasets"] == []


def test_an_imported_dataset_reports_the_measured_score(api_client, owner_headers):
    uploaded = _upload(api_client, owner_headers, "January").json()
    body = api_client.get("/api/v1/data/quality", headers=owner_headers).json()
    assert body["count"] == 1
    row = body["datasets"][0]
    assert row["name"] == "January"
    assert row["latest_score"] == pytest.approx(uploaded["quality_score"])
    assert row["rows_accepted"] == 3
    assert row["previous_score"] is None
    assert len(row["history"]) == 1


def test_the_missing_cells_show_up_as_an_issue_category(api_client, owner_headers):
    _upload(api_client, owner_headers, "January")
    row = api_client.get("/api/v1/data/quality", headers=owner_headers).json()["datasets"][0]
    assert row["issue_categories"], "two missing cells should be recorded as issues"
    assert sum(item["count"] for item in row["issue_categories"]) >= 2


def test_a_second_upload_is_its_own_dataset_until_a_reimport_exists(api_client, owner_headers):
    """Two uploads of the same file are two datasets, each with one run.

    There is no re-import endpoint yet, so a dataset's history holds one run.
    The change column reads from the previous run and therefore shows nothing
    until that endpoint exists. This test records that honestly instead of
    pretending a history that cannot happen.
    """

    _upload(api_client, owner_headers, "January")
    _upload(api_client, owner_headers, "January")
    body = api_client.get("/api/v1/data/quality", headers=owner_headers).json()
    assert body["count"] == 2
    for row in body["datasets"]:
        assert len(row["history"]) == 1
        assert row["previous_score"] is None


def test_the_quality_endpoint_needs_a_token(api_client):
    api_client.cookies.clear()
    assert api_client.get("/api/v1/data/quality").status_code == 401


def test_the_quality_page_is_served(api_client):
    response = api_client.get("/quality")
    assert response.status_code == 200
    assert "Data quality" in response.text


def test_a_reimport_adds_a_run_and_keeps_the_dataset_identity(api_client, owner_headers):
    created = _upload(api_client, owner_headers, "January").json()
    dataset_id = created["id"]

    better = b"date,item,units,revenue\n2026-01-01,A,3,30\n2026-01-02,B,4,50\n2026-01-03,C,5,60\n"
    response = api_client.post(
        "/api/v1/data/datasets/%s/reimport" % dataset_id,
        headers=owner_headers,
        files={"file": ("january-v2.csv", better, "text/csv")},
    )
    assert response.status_code == 201, response.text
    assert response.json()["id"] == dataset_id

    body = api_client.get("/api/v1/data/quality", headers=owner_headers).json()
    assert body["count"] == 1, "a re-import must not create a second dataset"
    row = body["datasets"][0]
    assert len(row["history"]) == 2
    assert row["previous_score"] is not None
    assert row["latest_score"] == 100.0, "the second file has no missing cells"


def test_a_reimport_replaces_the_rows_rather_than_appending(api_client, owner_headers):
    created = _upload(api_client, owner_headers, "January").json()
    dataset_id = created["id"]
    smaller = b"date,item,units,revenue\n2026-01-01,A,3,30\n"
    api_client.post(
        "/api/v1/data/datasets/%s/reimport" % dataset_id,
        headers=owner_headers,
        files={"file": ("small.csv", smaller, "text/csv")},
    )
    detail = api_client.get("/api/v1/data/datasets/%s" % dataset_id, headers=owner_headers).json()
    assert detail["rows"] == 1


def test_a_reimport_of_a_broken_file_leaves_the_dataset_alone(api_client, owner_headers):
    created = _upload(api_client, owner_headers, "January").json()
    dataset_id = created["id"]
    response = api_client.post(
        "/api/v1/data/datasets/%s/reimport" % dataset_id,
        headers=owner_headers,
        files={"file": ("broken.json", b"{not json", "application/json")},
    )
    assert response.status_code == 422
    detail = api_client.get("/api/v1/data/datasets/%s" % dataset_id, headers=owner_headers).json()
    assert detail["rows"] == 3, "the previous import must survive a refused one"
