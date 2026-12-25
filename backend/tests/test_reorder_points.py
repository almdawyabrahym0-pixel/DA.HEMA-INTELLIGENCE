"""Reorder point and safety stock: the formulas, checked against hand arithmetic.

The numbers here are computed by hand in the test, so the test fails if the
formula drifts, not merely if the code crashes.
"""

from __future__ import annotations

import math
from statistics import mean, pstdev

import pytest

from app.modules.identity.auth import create_organization, create_user
from app.modules.optimization.service import OptimisationError


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(
        session, email="reorder@data.test", full_name="Reorder", password="correct horse battery"
    )
    create_organization(session, name="Reorder Co", slug="reorder-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "reorder@data.test", "password": "correct horse battery"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


CSV = (
    b"date,item,units\n"
    b"2026-01-01,A,10\n"
    b"2026-02-01,A,20\n"
    b"2026-03-01,A,30\n"
    b"2026-01-01,B,5\n"
    b"2026-02-01,B,5\n"
    b"2026-03-01,B,5\n"
)


@pytest.fixture()
def dataset(api_client, owner_headers):
    response = api_client.post(
        "/api/v1/data/datasets",
        headers=owner_headers,
        files={"file": ("demand.csv", CSV, "text/csv")},
        data={"name": "Demand"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _post(api_client, headers, dataset_id, **overrides):
    body = {"dataset_id": dataset_id, "lead_time_periods": 2, "service_level": 0.95}
    body.update(overrides)
    return api_client.post("/api/v1/optimize/reorder", headers=headers, json=body)


def test_the_formula_matches_hand_arithmetic(api_client, owner_headers, dataset):
    body = _post(api_client, owner_headers, dataset["id"]).json()
    item = [entry for entry in body["items"] if entry["item"] == "A"][0]
    observations = [10.0, 20.0, 30.0]
    sigma = pstdev(observations)
    expected_safety = 1.65 * sigma * math.sqrt(2)
    expected_point = mean(observations) * 2 + expected_safety
    assert item["mean_demand"] == pytest.approx(20.0)
    assert item["demand_spread"] == pytest.approx(round(sigma, 3))
    assert item["safety_stock"] == pytest.approx(round(expected_safety, 2))
    assert item["reorder_point"] == pytest.approx(round(expected_point, 2))


def test_a_flat_item_needs_no_safety_stock(api_client, owner_headers, dataset):
    body = _post(api_client, owner_headers, dataset["id"]).json()
    item = [entry for entry in body["items"] if entry["item"] == "B"][0]
    assert item["demand_spread"] == 0
    assert item["safety_stock"] == 0
    assert item["reorder_point"] == pytest.approx(10.0)


def test_a_higher_service_level_holds_more_stock(api_client, owner_headers, dataset):
    low = _post(api_client, owner_headers, dataset["id"], service_level=0.9).json()
    high = _post(api_client, owner_headers, dataset["id"], service_level=0.99).json()
    low_a = [entry for entry in low["items"] if entry["item"] == "A"][0]
    high_a = [entry for entry in high["items"] if entry["item"] == "A"][0]
    assert high_a["safety_stock"] > low_a["safety_stock"]
    assert high["z"] > low["z"]


def test_a_service_level_outside_the_table_is_refused(api_client, owner_headers, dataset):
    response = _post(api_client, owner_headers, dataset["id"], service_level=0.93)
    assert response.status_code == 422
    assert "not interpolated" in response.text


def test_a_lead_time_of_zero_is_refused(api_client, owner_headers, dataset):
    response = _post(api_client, owner_headers, dataset["id"], lead_time_periods=0)
    assert response.status_code == 422


def test_the_answer_carries_its_formulas(api_client, owner_headers, dataset):
    body = _post(api_client, owner_headers, dataset["id"]).json()
    assert "z * sigma_demand" in body["formulas"]["safety_stock"]
    assert "mean_demand" in body["formulas"]["reorder_point"]
    assert body["z_from_table"] == "0.95"


def test_the_z_table_is_refused_rather_than_guessed():
    from app.modules.optimization.reorder import z_for

    with pytest.raises(OptimisationError):
        z_for(0.9123)
