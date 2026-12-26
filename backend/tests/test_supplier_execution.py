"""Executing an approved decision at the supplier.

The rules: only an approved decision can be ordered, the order copies the
lines the approver saw rather than recomputing them, preparing transmits
nothing, and confirming sends only when a transport and a supplier address are
both present. With either missing the order stays confirmed and its message is
a file for a person to send.
"""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user

PLAN = {
    "allocation": [
        {"sku": "A-100", "quantity": 10, "unit_cost": 30, "unit_price": 50, "cost": 300},
        {"sku": "B-200", "quantity": 4, "unit_cost": 25, "unit_price": 40, "cost": 100},
    ],
    "plan_margin": 400,
}


def _login(api_client, email: str, password: str) -> dict:
    response = api_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(session, email="buy@data.test", full_name="Buyer", password="correct horse battery")
    create_organization(session, name="Buy Co", slug="buy-co", owner=user)
    session.commit()
    return _login(api_client, "buy@data.test", "correct horse battery")


@pytest.fixture()
def approved_decision(api_client, owner_headers):
    created = api_client.post(
        "/api/v1/decisions",
        headers=owner_headers,
        json={
            "kind": "purchase_plan",
            "title": "Purchase plan for January",
            "summary": "Buy 10 of A-100 and 4 of B-200.",
            "payload": PLAN,
        },
    )
    assert created.status_code == 201, created.text
    decision_id = created.json()["id"]
    approved = api_client.post(
        "/api/v1/decisions/%s/approve" % decision_id, headers=owner_headers, json={"note": "ok"}
    )
    assert approved.status_code == 200, approved.text
    return approved.json()


def test_a_proposed_decision_cannot_be_ordered(api_client, owner_headers):
    created = api_client.post(
        "/api/v1/decisions",
        headers=owner_headers,
        json={"kind": "purchase_plan", "title": "Not yet", "summary": "s", "payload": PLAN},
    ).json()
    response = api_client.post(
        "/api/v1/decisions/%s/order" % created["id"],
        headers=owner_headers,
        json={"supplier_name": "Acme Supply"},
    )
    assert response.status_code == 400
    assert "approved" in response.text


def test_preparing_an_order_copies_the_approved_lines(api_client, owner_headers, approved_decision):
    response = api_client.post(
        "/api/v1/decisions/%s/order" % approved_decision["id"],
        headers=owner_headers,
        json={"supplier_name": "Acme Supply", "supplier_email": "orders@acme.test"},
    )
    assert response.status_code == 200, response.text
    order = response.json()
    assert order["status"] == "prepared"
    assert [line["sku"] for line in order["lines"]] == ["A-100", "B-200"]
    assert order["total_cost"] == 400.0
    assert order["sent_at"] is None


def test_preparing_the_same_decision_twice_returns_the_same_order(
    api_client, owner_headers, approved_decision
):
    first = api_client.post(
        "/api/v1/decisions/%s/order" % approved_decision["id"],
        headers=owner_headers,
        json={"supplier_name": "Acme Supply"},
    ).json()
    second = api_client.post(
        "/api/v1/decisions/%s/order" % approved_decision["id"],
        headers=owner_headers,
        json={"supplier_name": "Other Supplier"},
    ).json()
    assert first["id"] == second["id"]
    assert second["supplier_name"] == "Acme Supply"


def test_confirming_without_a_supplier_address_sends_nothing(
    api_client, owner_headers, approved_decision
):
    order = api_client.post(
        "/api/v1/decisions/%s/order" % approved_decision["id"],
        headers=owner_headers,
        json={"supplier_name": "Acme Supply"},
    ).json()
    response = api_client.post("/api/v1/orders/%s/confirm" % order["id"], headers=owner_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["order"]["status"] == "confirmed"
    assert body["order"]["sent_at"] is None
    assert "nothing was sent" in (body["message"] or "").lower()


def test_confirming_with_an_address_but_no_transport_sends_nothing_and_says_so(
    api_client, owner_headers, approved_decision
):
    order = api_client.post(
        "/api/v1/decisions/%s/order" % approved_decision["id"],
        headers=owner_headers,
        json={"supplier_name": "Acme Supply", "supplier_email": "orders@acme.test"},
    ).json()
    response = api_client.post("/api/v1/orders/%s/confirm" % order["id"], headers=owner_headers)
    body = response.json()
    assert body["order"]["status"] == "confirmed"
    assert body["order"]["sent_at"] is None
    assert "not configured" in (body["message"] or "").lower()


def test_the_order_message_can_be_downloaded_for_a_person_to_send(
    api_client, owner_headers, approved_decision
):
    order = api_client.post(
        "/api/v1/decisions/%s/order" % approved_decision["id"],
        headers=owner_headers,
        json={"supplier_name": "Acme Supply", "supplier_email": "orders@acme.test"},
    ).json()
    download = api_client.get("/api/v1/orders/%s/eml" % order["id"], headers=owner_headers)
    assert download.status_code == 200, download.text
    assert b"A-100" in download.content
    assert b"Total: 400.0" in download.content


def test_an_order_with_no_lines_is_refused(api_client, owner_headers):
    created = api_client.post(
        "/api/v1/decisions",
        headers=owner_headers,
        json={"kind": "cleanup", "title": "Cleanup", "summary": "s", "payload": {"rows_removed": 3}},
    ).json()
    api_client.post(
        "/api/v1/decisions/%s/approve" % created["id"], headers=owner_headers, json={}
    )
    response = api_client.post(
        "/api/v1/decisions/%s/order" % created["id"],
        headers=owner_headers,
        json={"supplier_name": "Acme Supply"},
    )
    assert response.status_code == 400
    assert "no purchase lines" in response.text


def test_an_order_refuses_a_supplier_email_that_is_not_one(
    api_client, owner_headers, approved_decision
):
    """The address is where the order goes, so a typo is refused instead of
    stored and used later (launch check, item 8)."""
    response = api_client.post(
        "/api/v1/decisions/%s/order" % approved_decision["id"],
        headers=owner_headers,
        json={"supplier_name": "Acme Supply", "supplier_email": "not-an-email"},
    )
    assert response.status_code in (400, 422), response.text
    assert "not valid" in response.text or "صحيح" in response.text
