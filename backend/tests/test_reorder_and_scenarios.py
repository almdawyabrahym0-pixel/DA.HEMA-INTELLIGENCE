"""Reorder points with real dispersion, and a comparison that cannot be read backwards.

Two defects this file pins down:

* the reorder point reported a spread of zero for every item when the file had
  no usable period column, because sigma was taken between periods and there was
  only ever one period - so safety stock was zero and the reorder point collapsed
  to the mean demand;
* the scenario comparison printed a signed difference (right minus left) beside
  two plans named left-then-right, so the sign read as inverted.
"""

from __future__ import annotations

import pytest

from app.modules.identity.auth import add_member, create_organization, create_user

# One period per item: no date column at all, and the units move a lot.
NO_DATE_CSV = (
    "sku,units,revenue,cost,stock\n"
    "A-100,3,150,90,40\n"
    "A-100,60,3000,1800,40\n"
    "A-100,12,600,360,40\n"
    "B-200,40,2000,1200,40\n"
    "B-200,5,250,150,40\n"
    "B-200,38,1900,1140,40\n"
)

# Several periods per item: the spread between periods is the right measure.
PERIODS_CSV = (
    "date,sku,units,revenue,cost,stock\n"
    "2026-01-05,A-100,10,500,300,4\n"
    "2026-02-05,A-100,40,2000,1200,4\n"
    "2026-03-05,A-100,20,1000,600,4\n"
    "2026-01-09,B-200,12,600,360,6\n"
    "2026-02-09,B-200,14,700,420,6\n"
    "2026-03-09,B-200,15,750,450,6\n"
)

PLAN_CSV = (
    "date,sku,units,revenue,cost,stock,reorder\n"
    "2026-01-05,A-100,10,500,300,4,20\n"
    "2026-01-20,B-200,12,600,360,6,20\n"
    "2026-02-03,C-300,7,210,140,2,20\n"
    "2026-02-18,A-100,11,550,330,3,20\n"
)


def _login(api_client, email: str, password: str) -> dict[str, str]:
    response = api_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    owner = create_user(
        session, email="reorder-owner@data.test", full_name="Reorder Owner", password="owner horse battery"
    )
    organization = create_organization(session, name="Reorder Co", slug="reorder-co", owner=owner)
    analyst = create_user(
        session, email="reorder-analyst@data.test", full_name="Reorder Analyst", password="analyst horse battery"
    )
    add_member(session, organization=organization, user=analyst, role_slug="analyst")
    session.commit()
    return _login(api_client, "reorder-owner@data.test", "owner horse battery")


def _import(api_client, headers, name: str, body: str) -> str:
    files = {"file": (name + ".csv", body.encode(), "text/csv")}
    response = api_client.post(
        "/api/v1/data/datasets", headers=headers, files=files, data={"name": name}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _reorder(api_client, headers, dataset_id: str, lead: float = 1.0):
    return api_client.post(
        "/api/v1/optimize/reorder",
        headers=headers,
        json={"dataset_id": dataset_id, "lead_time_periods": lead, "service_level": 0.95},
    )


def test_a_file_with_no_period_column_still_measures_dispersion(api_client, owner_headers):
    dataset_id = _import(api_client, owner_headers, "no dates", NO_DATE_CSV)
    response = _reorder(api_client, owner_headers, dataset_id)
    assert response.status_code == 200, response.text
    payload = response.json()

    assert payload["spread_basis"] == "line"
    for item in payload["items"]:
        assert item["demand_spread"] > 0, item
        assert item["safety_stock"] > 0, item
        assert item["reorder_point"] > item["mean_demand"], item

    # The spread is the spread of the item's own lines, not a placeholder zero.
    first = [item for item in payload["items"] if item["item"] == "A-100"][0]
    assert first["demand_spread"] == pytest.approx(25.02, abs=0.01)


def test_a_file_with_periods_measures_the_spread_between_them(api_client, owner_headers):
    dataset_id = _import(api_client, owner_headers, "with dates", PERIODS_CSV)
    response = _reorder(api_client, owner_headers, dataset_id)
    assert response.status_code == 200, response.text
    payload = response.json()

    assert payload["spread_basis"] == "period"
    for item in payload["items"]:
        assert item["spread_basis"] == "period"
        assert item["demand_spread"] > 0
    assert "spread between periods" in payload["note"]


def test_the_comparison_names_the_direction_of_the_gap(api_client, owner_headers):
    dataset_id = _import(api_client, owner_headers, "plans", PLAN_CSV)

    small = api_client.post(
        "/api/v1/optimize/scenarios",
        headers=owner_headers,
        json={"dataset_id": dataset_id, "name": "Tight", "assumptions": {"budget": 300.0, "capacity": 20.0}},
    )
    assert small.status_code == 201, small.text
    wide = api_client.post(
        "/api/v1/optimize/scenarios",
        headers=owner_headers,
        json={"dataset_id": dataset_id, "name": "Wide", "assumptions": {"budget": 3000.0, "capacity": 60.0}},
    )
    assert wide.status_code == 201, wide.text

    left_id, right_id = small.json()["id"], wide.json()["id"]
    response = api_client.get(
        "/api/v1/optimize/scenarios/compare",
        headers=owner_headers,
        params={"left": left_id, "right": right_id},
    )
    assert response.status_code == 200, response.text
    payload = response.json()

    left_margin = payload["left"]["expected_margin"]
    right_margin = payload["right"]["expected_margin"]
    assert right_margin >= left_margin

    # The signed difference is right minus left, and the gap is its size: a
    # reader who takes the difference as left minus right sees the opposite sign.
    assert payload["difference"]["expected_margin"] == pytest.approx(right_margin - left_margin, abs=0.01)
    assert payload["difference_basis"] == "right minus left"
    assert payload["margin_gap"] == pytest.approx(abs(right_margin - left_margin), abs=0.01)
    assert payload["better_margin"] == "Wide"


def test_the_reorder_note_is_in_arabic_when_the_page_is(api_client, owner_headers):
    dataset_id = _import(api_client, owner_headers, "no dates ar", NO_DATE_CSV)
    response = api_client.post(
        "/api/v1/optimize/reorder",
        headers={**owner_headers, "Cookie": "dahema_lang=ar"},
        json={"dataset_id": dataset_id, "lead_time_periods": 1.0, "service_level": 0.95},
    )
    assert response.status_code == 200, response.text
    note = response.json()["note"]
    assert "sigma" in note
    assert "service level" not in note
    assert "الفرق" in note
