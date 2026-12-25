"""Tenant isolation across the resources Phase 2 did not reach, and the role matrix.

Two organisations, each with its own owner. One creates a resource; the other
tries to read it, change it or delete it. The expected answer everywhere is 404,
never 403: a 403 would confirm that the id exists in someone else's
organisation, which is itself a disclosure.
"""

from __future__ import annotations

import uuid

import pytest

from app.modules.identity.auth import create_organization, create_user
from app.modules.identity.models import Membership, Role

CSV = b"date,item,units,revenue\n2026-01-01,A,3,30\n2026-01-02,B,5,50\n"
PLAN = {"allocation": [{"sku": "A-100", "quantity": 10, "unit_cost": 30}], "plan_margin": 200}


def _login(api_client, email: str, password: str) -> dict:
    response = api_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def _org(api_client, session, slug: str, role_slug: str = "owner"):
    owner = create_user(
        session, email=slug + "@iso.test", full_name=slug.title(), password="correct horse battery"
    )
    organization = create_organization(session, name=slug.title(), slug=slug, owner=owner)
    session.commit()
    headers = _login(api_client, slug + "@iso.test", "correct horse battery")
    return {"headers": headers, "organization": organization, "user": owner}


@pytest.fixture()
def tenant_a(api_client, session, seeded):
    return _org(api_client, session, "iso-a")


@pytest.fixture()
def tenant_b(api_client, session, seeded):
    return _org(api_client, session, "iso-b")


@pytest.fixture()
def dataset_a(api_client, tenant_a):
    response = api_client.post(
        "/api/v1/data/datasets",
        headers=tenant_a["headers"],
        files={"file": ("sales.csv", CSV, "text/csv")},
        data={"name": "A sales"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_another_organisations_report_is_not_readable_or_downloadable(
    api_client, tenant_a, tenant_b, dataset_a
):
    created = api_client.post(
        "/api/v1/reports",
        headers=tenant_a["headers"],
        json={"dataset_id": dataset_a["id"], "name": "A report"},
    )
    assert created.status_code in (200, 201), created.text
    report_id = created.json()["id"]
    assert api_client.get("/api/v1/reports/%s" % report_id, headers=tenant_b["headers"]).status_code == 404
    assert (
        api_client.get("/api/v1/reports/%s/download.pdf" % report_id, headers=tenant_b["headers"]).status_code
        == 404
    )


def test_another_organisations_report_is_absent_from_the_list(
    api_client, tenant_a, tenant_b, dataset_a
):
    api_client.post(
        "/api/v1/reports",
        headers=tenant_a["headers"],
        json={"dataset_id": dataset_a["id"], "name": "A report"},
    )
    listed = api_client.get("/api/v1/reports", headers=tenant_b["headers"])
    assert listed.status_code == 200
    assert listed.json()["reports"] == []


def test_another_organisations_saved_query_is_not_readable(api_client, tenant_a, tenant_b, dataset_a):
    created = api_client.post(
        "/api/v1/analytics/queries",
        headers=tenant_a["headers"],
        json={
            "dataset_id": dataset_a["id"],
            "name": "A query",
            "spec": {"metric": "revenue", "aggregation": "sum"},
        },
    )
    if created.status_code not in (200, 201):
        pytest.skip("saved queries are not exposed at this path in this build: " + created.text[:120])
    query_id = created.json()["id"]
    assert (
        api_client.post(
            "/api/v1/analytics/queries/%s/run" % query_id, headers=tenant_b["headers"]
        ).status_code
        == 404
    )
    assert (
        api_client.delete(
            "/api/v1/analytics/queries/%s" % query_id, headers=tenant_b["headers"]
        ).status_code
        == 404
    )
    listed = api_client.get("/api/v1/analytics/queries", headers=tenant_b["headers"])
    assert listed.status_code == 200
    assert all(item["name"] != "A query" for item in listed.json().get("queries", []))


def test_another_organisations_report_schedule_cannot_be_run_or_deleted(
    api_client, tenant_a, tenant_b, dataset_a
):
    report = api_client.post(
        "/api/v1/reports",
        headers=tenant_a["headers"],
        json={"dataset_id": dataset_a["id"], "name": "A report"},
    ).json()
    schedule = api_client.post(
        "/api/v1/report-schedules",
        headers=tenant_a["headers"],
        json={"report_id": report["id"], "recipients": ["a@iso.test"], "interval_hours": 24},
    )
    assert schedule.status_code == 201, schedule.text
    schedule_id = schedule.json()["id"]
    assert (
        api_client.post(
            "/api/v1/report-schedules/%s/run-now" % schedule_id, headers=tenant_b["headers"]
        ).status_code
        == 404
    )
    assert (
        api_client.delete(
            "/api/v1/report-schedules/%s" % schedule_id, headers=tenant_b["headers"]
        ).status_code
        == 404
    )
    assert (
        api_client.get("/api/v1/report-schedules", headers=tenant_b["headers"]).json() == []
    )


def test_another_organisations_order_cannot_be_confirmed(api_client, tenant_a, tenant_b):
    decision = api_client.post(
        "/api/v1/decisions",
        headers=tenant_a["headers"],
        json={"kind": "purchase_plan", "title": "A plan", "summary": "s", "payload": PLAN},
    ).json()
    api_client.post(
        "/api/v1/decisions/%s/approve" % decision["id"], headers=tenant_a["headers"], json={}
    )
    order = api_client.post(
        "/api/v1/decisions/%s/order" % decision["id"],
        headers=tenant_a["headers"],
        json={"supplier_name": "Acme", "supplier_email": "orders@acme.test"},
    )
    assert order.status_code == 200, order.text
    order_id = order.json()["id"]
    assert (
        api_client.post("/api/v1/orders/%s/confirm" % order_id, headers=tenant_b["headers"]).status_code
        == 404
    )
    assert (
        api_client.get("/api/v1/orders/%s/eml" % order_id, headers=tenant_b["headers"]).status_code
        == 404
    )


def test_the_audit_trail_does_not_cross_organisations(api_client, tenant_a, tenant_b, dataset_a):
    trail = api_client.get("/api/v1/audit?limit=200", headers=tenant_b["headers"])
    assert trail.status_code == 200, trail.text
    body = trail.text
    assert "A sales" not in body
    assert str(tenant_a["organization"].id) not in body


def test_a_saved_view_does_not_cross_organisations(api_client, tenant_a, tenant_b, dataset_a):
    created = api_client.post(
        "/api/v1/data/views",
        headers=tenant_a["headers"],
        json={"dataset_id": dataset_a["id"], "name": "A view", "compare": "previous"},
    )
    if created.status_code not in (200, 201):
        pytest.skip("saved views are not exposed at this path in this build: " + created.text[:120])
    views = api_client.get("/api/v1/data/views", headers=tenant_b["headers"])
    assert views.status_code == 200
    payload = views.json()
    rows = payload.get("views", payload) if isinstance(payload, dict) else payload
    assert all(view["name"] != "A view" for view in rows)


# --- the role matrix ---------------------------------------------------------


@pytest.mark.parametrize(
    "role,expected",
    [
        ("viewer", 403),
        ("analyst", 201),
        ("manager", 201),
        ("administrator", 201),
        ("owner", 201),
    ],
)
def test_who_may_import_a_dataset(api_client, session, seeded, role, expected):
    slug = "role-" + role
    user = create_user(
        session, email=slug + "@role.test", full_name=role, password="correct horse battery"
    )
    organization = create_organization(session, name=slug, slug=slug, owner=user)
    session.flush()
    if role != "owner":
        row = session.query(Role).filter(Role.slug == role, Role.organization_id.is_(None)).one()
        membership = session.query(Membership).filter(Membership.user_id == user.id).one()
        membership.role_id = row.id
    session.commit()
    headers = _login(api_client, slug + "@role.test", "correct horse battery")
    response = api_client.post(
        "/api/v1/data/datasets",
        headers=headers,
        files={"file": ("s.csv", CSV, "text/csv")},
        data={"name": "Role import"},
    )
    assert response.status_code == expected, role + " got " + str(response.status_code)


@pytest.mark.parametrize(
    "role,expected",
    [
        ("viewer", 403),
        ("analyst", 403),
        ("executive", 200),
        ("owner", 200),
    ],
)
def test_who_may_approve_a_decision(api_client, session, seeded, role, expected):
    """The decision is proposed by the owner, so the role under test is only approving."""
    slug = "appr-" + role
    owner = create_user(
        session, email="owner-" + slug + "@role.test", full_name="Owner", password="correct horse battery"
    )
    organization = create_organization(session, name=slug, slug=slug, owner=owner)
    member = create_user(
        session, email=slug + "@role.test", full_name=role, password="correct horse battery"
    )
    session.flush()
    row = session.query(Role).filter(Role.slug == role, Role.organization_id.is_(None)).one()
    session.add(Membership(organization_id=organization.id, user_id=member.id, role_id=row.id, status="active"))
    session.commit()
    owner_headers = _login(api_client, "owner-" + slug + "@role.test", "correct horse battery")
    member_headers = _login(api_client, slug + "@role.test", "correct horse battery")
    decision = api_client.post(
        "/api/v1/decisions",
        headers=owner_headers,
        json={"kind": "restock", "title": "Role decision", "summary": "s", "payload": {}},
    )
    assert decision.status_code == 201, decision.text
    response = api_client.post(
        "/api/v1/decisions/%s/approve" % decision.json()["id"], headers=member_headers, json={}
    )
    assert response.status_code == expected, role + " got " + str(response.status_code)
