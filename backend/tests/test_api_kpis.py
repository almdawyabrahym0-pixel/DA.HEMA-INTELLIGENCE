"""User-defined KPIs: a measured value, a computed status, and a real history.

The rules: the value is computed from the rows, the status is computed from the
value and the target, and every change writes an immutable version.
"""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user

CSV = (
    b"date,item,region,units,revenue\n"
    b"2026-01-01,A,North,3,30\n"
    b"2026-01-02,B,North,5,50\n"
    b"2026-01-03,C,South,2,20\n"
)


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(
        session, email="kpi@data.test", full_name="KPI Owner", password="correct horse battery"
    )
    create_organization(session, name="KPI Co", slug="kpi-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "kpi@data.test", "password": "correct horse battery"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def dataset(api_client, owner_headers):
    response = api_client.post(
        "/api/v1/data/datasets",
        headers=owner_headers,
        files={"file": ("sales.csv", CSV, "text/csv")},
        data={"name": "Sales"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create(api_client, headers, dataset_id, **overrides):
    body = {
        "dataset_id": dataset_id,
        "name": "Revenue",
        "spec": {"metric": "revenue", "aggregation": "sum"},
        "target": 100,
        "direction": "higher_is_better",
    }
    body.update(overrides)
    return api_client.post("/api/v1/analytics/kpis", headers=headers, json=body)


def test_a_kpi_reports_its_measured_value_and_status(api_client, owner_headers, dataset):
    response = _create(api_client, owner_headers, dataset["id"])
    assert response.status_code == 201, response.text
    listed = api_client.get("/api/v1/analytics/kpis", headers=owner_headers).json()
    assert listed["count"] == 1
    item = listed["kpis"][0]
    assert item["value"] == 100.0
    assert item["status"] == "on_target"
    assert item["version"] == 1


def test_a_lower_is_better_kpi_is_judged_the_other_way(api_client, owner_headers, dataset):
    _create(
        api_client,
        owner_headers,
        dataset["id"],
        name="Units",
        spec={"metric": "units", "aggregation": "sum"},
        target=5,
        direction="lower_is_better",
        warning_at=8,
        critical_at=12,
    )
    item = api_client.get("/api/v1/analytics/kpis", headers=owner_headers).json()["kpis"][0]
    assert item["value"] == 10.0
    assert item["status"] == "warning"


def test_a_target_that_is_missed_is_not_reported_as_on_target(api_client, owner_headers, dataset):
    _create(api_client, owner_headers, dataset["id"], target=500)
    item = api_client.get("/api/v1/analytics/kpis", headers=owner_headers).json()["kpis"][0]
    assert item["value"] == 100.0
    assert item["status"] == "below_target"


def test_an_update_writes_a_second_version(api_client, owner_headers, dataset):
    created = _create(api_client, owner_headers, dataset["id"]).json()
    updated = api_client.patch(
        "/api/v1/analytics/kpis/%s" % created["id"],
        headers=owner_headers,
        json={"target": 50, "note": "Lowered after the board review"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["version"] == 2

    versions = api_client.get(
        "/api/v1/analytics/kpis/%s/versions" % created["id"], headers=owner_headers
    ).json()
    assert [item["version"] for item in versions] == [2, 1]
    assert versions[0]["snapshot"]["target"] == 50
    assert versions[1]["snapshot"]["target"] == 100
    assert versions[0]["note"] == "Lowered after the board review"


def test_a_kpi_needs_a_target(api_client, owner_headers, dataset):
    response = api_client.post(
        "/api/v1/analytics/kpis",
        headers=owner_headers,
        json={
            "dataset_id": dataset["id"],
            "name": "No target",
            "spec": {"metric": "revenue", "aggregation": "sum"},
        },
    )
    assert response.status_code == 422


def test_thresholds_must_be_in_the_right_order(api_client, owner_headers, dataset):
    response = _create(
        api_client,
        owner_headers,
        dataset["id"],
        warning_at=200,
        critical_at=300,
    )
    assert response.status_code == 422
    assert "critical" in response.text.lower()


def test_half_a_threshold_pair_is_refused(api_client, owner_headers, dataset):
    response = _create(api_client, owner_headers, dataset["id"], warning_at=50)
    assert response.status_code == 422


def test_a_kpi_carries_its_owner_and_department(api_client, owner_headers, dataset):
    _create(
        api_client,
        owner_headers,
        dataset["id"],
        owner_name="Mona",
        department="Sales",
        unit="EGP",
    )
    item = api_client.get("/api/v1/analytics/kpis", headers=owner_headers).json()["kpis"][0]
    assert item["owner_name"] == "Mona"
    assert item["department"] == "Sales"
    assert item["unit"] == "EGP"


def test_a_kpi_can_be_deleted(api_client, owner_headers, dataset):
    created = _create(api_client, owner_headers, dataset["id"]).json()
    assert api_client.delete(
        "/api/v1/analytics/kpis/%s" % created["id"], headers=owner_headers
    ).status_code == 204
    assert api_client.get("/api/v1/analytics/kpis", headers=owner_headers).json()["count"] == 0
