"""Optimisation and decision records, end to end through the API."""

from __future__ import annotations

import pytest

from app.modules.identity.auth import add_member, create_organization, create_user

STOCK_CSV = (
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
def org(session, seeded):
    owner = create_user(session, email="opt-owner@data.test", full_name="Opt Owner", password="owner horse battery")
    organization = create_organization(session, name="Opt Co", slug="opt-co", owner=owner)
    analyst = create_user(session, email="opt-analyst@data.test", full_name="Analyst", password="analyst horse battery")
    add_member(session, organization=organization, user=analyst, role_slug="analyst")
    executive = create_user(session, email="opt-exec@data.test", full_name="Exec", password="exec horse battery")
    add_member(session, organization=organization, user=executive, role_slug="executive")
    session.commit()
    return organization


@pytest.fixture()
def owner_headers(api_client, org):
    return _login(api_client, "opt-owner@data.test", "owner horse battery")


@pytest.fixture()
def analyst_headers(api_client, org):
    return _login(api_client, "opt-analyst@data.test", "analyst horse battery")


@pytest.fixture()
def exec_headers(api_client, org):
    return _login(api_client, "opt-exec@data.test", "exec horse battery")


@pytest.fixture()
def dataset_id(api_client, owner_headers):
    files = {"file": ("stock.csv", STOCK_CSV.encode(), "text/csv")}
    response = api_client.post(
        "/api/v1/data/datasets", headers=owner_headers, files=files, data={"name": "Stock plan"}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _optimise(api_client, headers, dataset_id, budget=1000.0, capacity=50.0):
    return api_client.post(
        "/api/v1/optimize",
        headers=headers,
        json={"dataset_id": dataset_id, "budget": budget, "capacity": capacity},
    )


def test_the_plan_respects_the_budget_and_the_storage_limit(api_client, analyst_headers, dataset_id):
    response = _optimise(api_client, analyst_headers, dataset_id, budget=400.0, capacity=10.0)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "optimal"
    assert body["allocation"], "a feasible budget must produce quantities"
    assert sum(line["cost"] for line in body["allocation"]) <= 400.0 + 1e-6
    assert sum(line["quantity"] for line in body["allocation"]) <= 10 + 1e-9
    assert body["plan_margin"] > 0
    # every recommended line is whole units and never more than the shortfall
    for line in body["allocation"]:
        assert line["quantity"] == int(line["quantity"])
        assert line["quantity"] <= line["shortfall"] + 1e-6


def test_a_tighter_budget_never_earns_more_margin(api_client, analyst_headers, dataset_id):
    wide = _optimise(api_client, analyst_headers, dataset_id, budget=1000.0, capacity=100.0).json()
    tight = _optimise(api_client, analyst_headers, dataset_id, budget=100.0, capacity=100.0).json()
    assert wide["plan_margin"] >= tight["plan_margin"]


def test_the_plan_says_which_constraint_is_binding(api_client, analyst_headers, dataset_id):
    body = _optimise(api_client, analyst_headers, dataset_id, budget=50.0, capacity=100.0).json()
    assert "budget" in body["binding_constraints"]


def test_a_dataset_without_a_cost_column_is_refused_with_a_reason(api_client, owner_headers):
    files = {"file": ("plain.csv", b"date,sku,units,revenue\n2026-01-05,A,1,10\n", "text/csv")}
    created = api_client.post(
        "/api/v1/data/datasets", headers=owner_headers, files=files, data={"name": "No cost"}
    ).json()
    response = _optimise(api_client, owner_headers, created["id"])
    assert response.status_code == 400
    assert "cost" in response.text.lower()


def test_a_viewer_cannot_run_optimisation(api_client, owner_headers, dataset_id, session, org):
    viewer = create_user(session, email="opt-viewer@data.test", full_name="Viewer", password="viewer horse battery")
    add_member(session, organization=org, user=viewer, role_slug="viewer")
    session.commit()
    headers = _login(api_client, "opt-viewer@data.test", "viewer horse battery")
    assert _optimise(api_client, headers, dataset_id).status_code == 403


def test_a_proposal_can_be_approved_once(api_client, analyst_headers, exec_headers, dataset_id):
    plan = _optimise(api_client, analyst_headers, dataset_id).json()
    proposed = api_client.post(
        "/api/v1/decisions",
        headers=analyst_headers,
        json={
            "title": "January purchase plan",
            "summary": "Cover the shortfall on three items within the budget.",
            "kind": "purchase_plan",
            "dataset_id": dataset_id,
            "payload": plan,
        },
    )
    assert proposed.status_code == 201, proposed.text
    decision = proposed.json()
    assert decision["status"] == "proposed"

    approved = api_client.post(
        f"/api/v1/decisions/{decision['id']}/approve",
        headers=exec_headers,
        json={"note": "Approved for January."},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["decided_at"]
    assert approved.json()["decision_note"] == "Approved for January."
    # the evidence travels with the decision
    assert approved.json()["payload"]["objective"] == plan["objective"]

    again = api_client.post(
        f"/api/v1/decisions/{decision['id']}/reject", headers=exec_headers, json={}
    )
    assert again.status_code == 409


def test_an_analyst_cannot_approve_a_decision(api_client, analyst_headers, dataset_id):
    plan = _optimise(api_client, analyst_headers, dataset_id).json()
    decision = api_client.post(
        "/api/v1/decisions",
        headers=analyst_headers,
        json={"title": "Self approval", "summary": "No.", "payload": plan, "dataset_id": dataset_id},
    ).json()
    response = api_client.post(
        f"/api/v1/decisions/{decision['id']}/approve", headers=analyst_headers, json={}
    )
    assert response.status_code == 403


def test_decisions_are_scoped_to_the_organisation(api_client, analyst_headers, dataset_id, session, seeded):
    plan = _optimise(api_client, analyst_headers, dataset_id).json()
    decision = api_client.post(
        "/api/v1/decisions",
        headers=analyst_headers,
        json={"title": "Scoped", "summary": "Only mine.", "payload": plan, "dataset_id": dataset_id},
    ).json()
    other = create_user(session, email="dec-other@data.test", full_name="Other", password="another horse battery")
    create_organization(session, name="Other Dec Co", slug="other-dec-co", owner=other)
    session.commit()
    headers = _login(api_client, "dec-other@data.test", "another horse battery")
    assert api_client.get("/api/v1/decisions", headers=headers).json() == []
    assert api_client.get(f"/api/v1/decisions/{decision['id']}", headers=headers).status_code == 404


def test_the_decision_list_can_be_filtered_by_status(api_client, analyst_headers, exec_headers, dataset_id):
    plan = _optimise(api_client, analyst_headers, dataset_id).json()
    first = api_client.post(
        "/api/v1/decisions",
        headers=analyst_headers,
        json={"title": "One", "summary": "s", "payload": plan, "dataset_id": dataset_id},
    ).json()
    api_client.post(
        "/api/v1/decisions",
        headers=analyst_headers,
        json={"title": "Two", "summary": "s", "payload": plan, "dataset_id": dataset_id},
    )
    api_client.post(f"/api/v1/decisions/{first['id']}/reject", headers=exec_headers, json={})
    rejected = api_client.get("/api/v1/decisions?status=rejected", headers=exec_headers).json()
    proposed = api_client.get("/api/v1/decisions?status=proposed", headers=exec_headers).json()
    assert len(rejected) == 1 and rejected[0]["title"] == "One"
    assert len(proposed) == 1 and proposed[0]["title"] == "Two"
