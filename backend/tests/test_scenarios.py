"""Scenario comparison: two sets of assumptions, recomputed and compared.

The rule: a scenario stores inputs only, both sides are recomputed at comparison
time, and a comparison across two different datasets is refused because the
difference would then be the data rather than the assumptions.
"""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user

CSV = (
    b"date,item,units,revenue,cost,stock\n"
    b"2026-01-01,A,10,100,60,5\n"
    b"2026-01-02,B,20,400,200,2\n"
    b"2026-01-03,C,15,300,150,8\n"
)


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(
        session, email="scenario@data.test", full_name="Scenario", password="correct horse battery"
    )
    create_organization(session, name="Scenario Co", slug="scenario-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "scenario@data.test", "password": "correct horse battery"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def dataset(api_client, owner_headers):
    response = api_client.post(
        "/api/v1/data/datasets",
        headers=owner_headers,
        files={"file": ("plan.csv", CSV, "text/csv")},
        data={"name": "Plan"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _scenario(api_client, headers, dataset_id, name, budget, capacity):
    return api_client.post(
        "/api/v1/optimize/scenarios",
        headers=headers,
        json={"dataset_id": dataset_id, "name": name, "assumptions": {"budget": budget, "capacity": capacity}},
    )


def test_two_scenarios_are_compared_and_the_difference_is_reported(api_client, owner_headers, dataset):
    small = _scenario(api_client, owner_headers, dataset["id"], "Tight budget", 100, 50).json()
    large = _scenario(api_client, owner_headers, dataset["id"], "Loose budget", 1000, 500).json()

    response = api_client.get(
        "/api/v1/optimize/scenarios/compare?left=%s&right=%s" % (small["id"], large["id"]),
        headers=owner_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["left"]["name"] == "Tight budget"
    assert body["right"]["name"] == "Loose budget"
    assert body["difference"]["expected_margin"] is not None
    assert body["difference"]["expected_margin"] >= 0, "a larger budget cannot produce less margin here"
    assert body["better_margin"] in {"Tight budget", "Loose budget"}


def test_a_scenario_without_a_budget_is_refused(api_client, owner_headers, dataset):
    response = api_client.post(
        "/api/v1/optimize/scenarios",
        headers=owner_headers,
        json={"dataset_id": dataset["id"], "name": "No budget", "assumptions": {"capacity": 10}},
    )
    assert response.status_code == 422
    assert "budget" in response.text


def test_a_scenario_with_a_negative_budget_is_refused(api_client, owner_headers, dataset):
    response = _scenario(api_client, owner_headers, dataset["id"], "Negative", -5, 10)
    assert response.status_code == 422


def test_comparing_two_different_datasets_is_refused(api_client, owner_headers, dataset):
    other = api_client.post(
        "/api/v1/data/datasets",
        headers=owner_headers,
        files={"file": ("plan2.csv", CSV, "text/csv")},
        data={"name": "Plan two"},
    ).json()
    left = _scenario(api_client, owner_headers, dataset["id"], "Left", 100, 50).json()
    right = _scenario(api_client, owner_headers, other["id"], "Right", 200, 60).json()
    response = api_client.get(
        "/api/v1/optimize/scenarios/compare?left=%s&right=%s" % (left["id"], right["id"]),
        headers=owner_headers,
    )
    assert response.status_code == 422
    assert "same dataset" in response.text


def test_scenarios_are_listed_and_can_be_deleted(api_client, owner_headers, dataset):
    created = _scenario(api_client, owner_headers, dataset["id"], "Tight budget", 100, 50).json()
    assert api_client.get("/api/v1/optimize/scenarios", headers=owner_headers).json()["count"] == 1
    assert api_client.delete(
        "/api/v1/optimize/scenarios/%s" % created["id"], headers=owner_headers
    ).status_code == 204
    assert api_client.get("/api/v1/optimize/scenarios", headers=owner_headers).json()["count"] == 0
