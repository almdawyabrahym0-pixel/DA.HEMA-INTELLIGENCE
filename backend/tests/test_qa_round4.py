"""The sweep's first three fixes: a KPI's total, the order picker, a backwards period.

Each test pins the behaviour a reader sees, not the shape of the code:

* a KPI defined on a grouped query measures every row the filters keep, so the
  value is the total and the status is judged on that total;
* "prepare an order" has an approved decision to work with, chosen for the
  reader instead of demanded from them with no way to pick;
* a period that runs backwards is refused with a sentence, not answered with an
  empty report and the two dates printed the wrong way round.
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

REVERSED_EN = "The start date must be on or before the end date."
REVERSED_AR = "تاريخ البداية لازم يكون قبل تاريخ النهاية أو زيه."


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(
        session, email="sweep@data.test", full_name="Sweep Owner", password="correct horse battery"
    )
    create_organization(session, name="Sweep Co", slug="sweep-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "sweep@data.test", "password": "correct horse battery"}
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


def test_a_kpi_on_a_grouped_query_measures_the_total(api_client, owner_headers, dataset):
    """Units by item is 3, 5 and 2. The KPI measures 10, not the first group."""

    created = api_client.post(
        "/api/v1/analytics/kpis",
        headers=owner_headers,
        json={
            "dataset_id": dataset["id"],
            "name": "Units by item",
            "spec": {"group_by": "item", "metric": "units", "aggregation": "sum"},
            "target": 10,
            "direction": "higher_is_better",
        },
    )
    assert created.status_code == 201, created.text

    listed = api_client.get("/api/v1/analytics/kpis", headers=owner_headers)
    assert listed.status_code == 200, listed.text
    item = listed.json()["kpis"][0]
    assert item["value"] == 10.0, "a KPI measures every row the filters keep, not one group"
    assert item["status"] == "on_target", "10 against a target of 10 is healthy"
    assert item["rows_matched"] == 3


def test_a_grouped_kpi_with_two_groupings_still_measures_the_total(
    api_client, owner_headers, dataset
):
    """Two groupings made the same mistake twice: one cell instead of the total."""

    created = api_client.post(
        "/api/v1/analytics/kpis",
        headers=owner_headers,
        json={
            "dataset_id": dataset["id"],
            "name": "Units by item and region",
            "spec": {
                "group_by": "item",
                "group_by_2": "region",
                "metric": "units",
                "aggregation": "sum",
            },
            "target": 10,
            "direction": "higher_is_better",
        },
    )
    assert created.status_code == 201, created.text
    item = api_client.get("/api/v1/analytics/kpis", headers=owner_headers).json()["kpis"][0]
    assert item["value"] == 10.0
    assert item["status"] == "on_target"


def test_the_ungrouped_kpi_is_unchanged(api_client, owner_headers, dataset):
    """The fix must not move a KPI that never had a grouping."""

    created = api_client.post(
        "/api/v1/analytics/kpis",
        headers=owner_headers,
        json={
            "dataset_id": dataset["id"],
            "name": "Revenue",
            "spec": {"metric": "revenue", "aggregation": "sum"},
            "target": 100,
            "direction": "higher_is_better",
        },
    )
    assert created.status_code == 201, created.text
    item = api_client.get("/api/v1/analytics/kpis", headers=owner_headers).json()["kpis"][0]
    assert item["value"] == 100.0
    assert item["status"] == "on_target"


def test_a_backwards_period_is_refused_by_analytics(api_client, owner_headers, dataset):
    response = api_client.get(
        "/api/v1/data/datasets/%s/analytics?start=2026-12-31&end=2026-01-01" % dataset["id"],
        headers=owner_headers,
    )
    assert response.status_code == 422, response.text
    error = response.json()["error"]
    assert error["code"] == "period_reversed"
    assert error["message"] == REVERSED_EN


def test_a_backwards_period_is_refused_in_arabic_when_the_page_is_arabic(
    api_client, owner_headers, dataset
):
    response = api_client.get(
        "/api/v1/data/datasets/%s/analytics?start=2026-12-31&end=2026-01-01" % dataset["id"],
        headers=owner_headers,
        cookies={"dahema_lang": "ar"},
    )
    assert response.status_code == 422, response.text
    error = response.json()["error"]
    assert error["code"] == "period_reversed"
    assert error["message"] == REVERSED_AR


def test_a_backwards_period_is_refused_before_a_report_is_written(
    api_client, owner_headers, dataset
):
    response = api_client.post(
        "/api/v1/reports",
        headers=owner_headers,
        json={
            "dataset_id": dataset["id"],
            "name": "Backwards",
            "start": "2026-12-31",
            "end": "2026-01-01",
        },
    )
    assert response.status_code == 422, response.text
    error = response.json()["error"]
    assert error["code"] == "period_reversed"
    assert error["message"] == REVERSED_EN

    kept = api_client.get("/api/v1/reports", headers=owner_headers).json()
    assert kept["count"] == 0, "a refused period must not leave a report behind"


def test_a_period_of_one_day_is_still_allowed(api_client, owner_headers, dataset):
    """Start and end on the same day is a real period, not a backwards one."""

    response = api_client.get(
        "/api/v1/data/datasets/%s/analytics?start=2026-01-02&end=2026-01-02" % dataset["id"],
        headers=owner_headers,
    )
    assert response.status_code == 200, response.text


def test_the_order_button_offers_a_choice_and_picks_one_for_the_reader(api_client):
    """The page must not demand "choose an approved decision" with no way to choose."""

    asset = api_client.get("/assets/decisions.js")
    assert asset.status_code == 200, asset.text
    body = asset.text
    assert "chooseDefaultOrderTarget" in body, "an approved decision is chosen for the reader"
    assert "decisions.order.pick" in body, "the button says what it does"
