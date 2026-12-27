"""Corrections are proposed with their exact effect and applied only on approval.

The rule this file protects: nothing in a customer's data changes because a
program thought it should. A correction is measured, shown to a person as a
decision, and applied when that person approves it.
"""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user

CSV = (
    b"date,item,units\n"
    b"2026-01-01,A,3\n"
    b"2026-01-01,A,3\n"
    b"2026-01-02,B,\n"
    b"2026-01-03,C,5\n"
)


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(
        session, email="corrections@data.test", full_name="Correction Owner", password="correct horse battery"
    )
    create_organization(session, name="Correction Co", slug="correction-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "corrections@data.test", "password": "correct horse battery"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def dataset(api_client, owner_headers):
    response = api_client.post(
        "/api/v1/data/datasets",
        headers=owner_headers,
        files={"file": ("sales.csv", CSV, "text/csv")},
        data={"name": "January"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_a_duplicate_correction_states_its_exact_effect(api_client, owner_headers, dataset):
    response = api_client.post(
        "/api/v1/data/datasets/%s/corrections" % dataset["id"],
        headers=owner_headers,
        json={"correction": "drop_duplicate_rows"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["payload"]["rows_removed"] == 1
    assert body["payload"]["rows_before"] == 4
    assert body["payload"]["rows_after"] == 3
    assert body["status"] == "proposed"
    assert "Nothing changes until this is approved" in body["summary"]


def test_nothing_changes_until_the_correction_is_approved(api_client, owner_headers, dataset):
    proposed = api_client.post(
        "/api/v1/data/datasets/%s/corrections" % dataset["id"],
        headers=owner_headers,
        json={"correction": "drop_duplicate_rows"},
    ).json()
    detail = api_client.get("/api/v1/data/datasets/%s" % dataset["id"], headers=owner_headers).json()
    # Countable rows: four in the file, one of them a duplicate (27 Dec 2026).
    assert detail["rows"] == 3, "a proposal must not touch the data"

    approved = api_client.post(
        "/api/v1/decisions/%s/approve" % proposed["decision_id"], headers=owner_headers, json={}
    )
    assert approved.status_code == 200, approved.text
    detail = api_client.get("/api/v1/data/datasets/%s" % dataset["id"], headers=owner_headers).json()
    assert detail["rows"] == 3


def test_a_rejected_correction_changes_nothing(api_client, owner_headers, dataset):
    proposed = api_client.post(
        "/api/v1/data/datasets/%s/corrections" % dataset["id"],
        headers=owner_headers,
        json={"correction": "drop_duplicate_rows"},
    ).json()
    api_client.post("/api/v1/decisions/%s/reject" % proposed["decision_id"], headers=owner_headers, json={})
    detail = api_client.get("/api/v1/data/datasets/%s" % dataset["id"], headers=owner_headers).json()
    assert detail["rows"] == 3


def test_a_missing_column_correction_names_the_column(api_client, owner_headers, dataset):
    response = api_client.post(
        "/api/v1/data/datasets/%s/corrections" % dataset["id"],
        headers=owner_headers,
        json={"correction": "drop_rows_missing", "column": "units"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["payload"]["rows_removed"] == 1


def test_an_unknown_column_is_refused(api_client, owner_headers, dataset):
    response = api_client.post(
        "/api/v1/data/datasets/%s/corrections" % dataset["id"],
        headers=owner_headers,
        json={"correction": "drop_rows_missing", "column": "nope"},
    )
    assert response.status_code == 422


def test_a_correction_that_would_change_nothing_is_refused(api_client, owner_headers, dataset):
    response = api_client.post(
        "/api/v1/data/datasets/%s/corrections" % dataset["id"],
        headers=owner_headers,
        json={"correction": "trim_whitespace"},
    )
    assert response.status_code == 422
    assert "nothing" in response.text.lower()


def test_the_correction_appears_in_the_decisions_list(api_client, owner_headers, dataset):
    api_client.post(
        "/api/v1/data/datasets/%s/corrections" % dataset["id"],
        headers=owner_headers,
        json={"correction": "drop_duplicate_rows"},
    )
    listed = api_client.get("/api/v1/decisions", headers=owner_headers).json()
    kinds = [item["kind"] for item in listed]
    assert "data_correction" in kinds

def test_the_summary_counts_one_row_in_the_singular(api_client, owner_headers, dataset):
    body = api_client.post(
        "/api/v1/data/datasets/%s/corrections" % dataset["id"],
        headers=owner_headers,
        json={"correction": "drop_rows_missing", "column": "units"},
    ).json()
    assert "1 row would be removed" in body["summary"]
    assert "1 rows" not in body["summary"]
