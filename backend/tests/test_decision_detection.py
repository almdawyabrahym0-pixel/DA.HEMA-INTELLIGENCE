"""Issue detection: proposals made from the data, never approvals.

The rules: an item under its reorder point gets a restock proposal with the
quantity that fixes it, running detection twice does not duplicate the list, and
a dataset with nothing wrong produces nothing.
"""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user

LOW_STOCK = (
    b"date,item,units,revenue,cost,stock\n"
    b"2026-01-01,A,10,100,60,2\n"
    b"2026-02-01,A,12,120,72,2\n"
    b"2026-03-01,A,11,110,66,2\n"
)

PLENTY = (
    b"date,item,units,revenue,cost,stock\n"
    b"2026-01-01,A,1,10,6,900\n"
    b"2026-02-01,A,1,10,6,900\n"
    b"2026-03-01,A,1,10,6,900\n"
)


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(
        session, email="detect@data.test", full_name="Detect", password="correct horse battery"
    )
    create_organization(session, name="Detect Co", slug="detect-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "detect@data.test", "password": "correct horse battery"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def _upload(api_client, headers, content, name):
    response = api_client.post(
        "/api/v1/data/datasets",
        headers=headers,
        files={"file": ("stock.csv", content, "text/csv")},
        data={"name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_an_item_below_its_reorder_point_gets_a_restock_proposal(api_client, owner_headers):
    dataset = _upload(api_client, owner_headers, LOW_STOCK, "Low stock")
    response = api_client.post(
        "/api/v1/decisions/detect", headers=owner_headers, json={"dataset_id": dataset["id"]}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    restock = [item for item in body["proposed"] if item["kind"] == "restock"]
    assert restock, body
    assert restock[0]["title"] == "Restock A"

    decisions = api_client.get("/api/v1/decisions", headers=owner_headers).json()
    assert any(item["kind"] == "restock" for item in decisions)
    proposed = [item for item in decisions if item["kind"] == "restock"][0]
    assert proposed["payload"]["detected_by"] == "stock_below_reorder_point"
    assert proposed["payload"]["quantity"] > 0


def test_running_detection_twice_does_not_duplicate_the_list(api_client, owner_headers):
    dataset = _upload(api_client, owner_headers, LOW_STOCK, "Low stock")
    api_client.post("/api/v1/decisions/detect", headers=owner_headers, json={"dataset_id": dataset["id"]})
    second = api_client.post(
        "/api/v1/decisions/detect", headers=owner_headers, json={"dataset_id": dataset["id"]}
    ).json()
    assert second["proposed"] == []
    assert any("already open" in item["reason"] for item in second["skipped"])

    decisions = api_client.get("/api/v1/decisions", headers=owner_headers).json()
    restock = [item for item in decisions if item["kind"] == "restock"]
    assert len(restock) == 1


def test_a_healthy_dataset_produces_no_restock_proposal(api_client, owner_headers):
    dataset = _upload(api_client, owner_headers, PLENTY, "Plenty of stock")
    body = api_client.post(
        "/api/v1/decisions/detect", headers=owner_headers, json={"dataset_id": dataset["id"]}
    ).json()
    assert [item for item in body["proposed"] if item["kind"] == "restock"] == []


def test_detection_says_what_it_skipped_and_why(api_client, owner_headers):
    dataset = _upload(api_client, owner_headers, PLENTY, "Plenty of stock")
    body = api_client.post(
        "/api/v1/decisions/detect", headers=owner_headers, json={"dataset_id": dataset["id"]}
    ).json()
    assert body["note"].startswith("Detection proposes")
    assert isinstance(body["skipped"], list)
