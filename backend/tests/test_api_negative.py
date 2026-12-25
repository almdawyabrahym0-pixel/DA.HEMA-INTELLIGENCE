"""The negative path, across every endpoint group.

A happy path proves a feature works when it is used correctly. These prove it
behaves when it is used badly: no token, a token from another organisation, an
id that does not exist, a body that is not the right shape, a number where a
string belongs, and the wrong method. Each case asserts the status code the
client is promised, not merely "not 200".
"""

from __future__ import annotations

import uuid

import pytest

from app.modules.identity.auth import create_organization, create_user

CSV = b"date,item,units,revenue\n2026-01-01,A,3,30\n2026-01-02,B,5,50\n"
UNKNOWN = str(uuid.uuid4())


def _login(api_client, email: str, password: str) -> dict:
    response = api_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def tenant_a(api_client, session, seeded):
    user = create_user(session, email="a@neg.test", full_name="A Owner", password="correct horse battery")
    create_organization(session, name="Neg A", slug="neg-a", owner=user)
    session.commit()
    return _login(api_client, "a@neg.test", "correct horse battery")


@pytest.fixture()
def tenant_b(api_client, session, seeded):
    user = create_user(session, email="b@neg.test", full_name="B Owner", password="correct horse battery")
    create_organization(session, name="Neg B", slug="neg-b", owner=user)
    session.commit()
    return _login(api_client, "b@neg.test", "correct horse battery")


@pytest.fixture()
def dataset_a(api_client, tenant_a):
    response = api_client.post(
        "/api/v1/data/datasets",
        headers=tenant_a,
        files={"file": ("sales.csv", CSV, "text/csv")},
        data={"name": "A sales"},
    )
    assert response.status_code == 201, response.text
    return response.json()


# --- no credential -----------------------------------------------------------


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/v1/data/datasets"),
        ("get", "/api/v1/decisions"),
        ("get", "/api/v1/reports"),
        ("get", "/api/v1/analytics/kpis"),
        ("get", "/api/v1/members"),
        ("get", "/api/v1/api-keys"),
        ("get", "/api/v1/webhooks"),
        ("get", "/api/v1/report-schedules"),
        ("get", "/api/v1/alerts/events"),
        ("get", "/api/v1/notifications"),
        ("post", "/api/v1/decisions"),
        ("post", "/api/v1/api-keys"),
    ],
)
def test_every_protected_route_refuses_an_anonymous_caller(api_client, method, path):
    # The cookies are cleared first: a client that signed in earlier still
    # carries the session cookie, and leaving it would make this test pass or
    # fail for the wrong reason.
    api_client.cookies.clear()
    if method == "post":
        response = api_client.post(path, json={})
    else:
        response = api_client.get(path)
    assert response.status_code == 401, path + " returned " + str(response.status_code)


def test_a_made_up_token_is_refused(api_client):
    api_client.cookies.clear()
    response = api_client.get(
        "/api/v1/data/datasets", headers={"Authorization": "Bearer not-a-real-token"}
    )
    assert response.status_code == 401


def test_a_token_without_the_bearer_prefix_is_refused(api_client, tenant_a):
    token = tenant_a["Authorization"].split(" ", 1)[1]
    api_client.cookies.clear()
    response = api_client.get("/api/v1/data/datasets", headers={"Authorization": token})
    assert response.status_code == 401


# --- unknown and malformed ids ----------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/data/datasets/%s" % UNKNOWN,
        "/api/v1/reports/%s" % UNKNOWN,
        "/api/v1/decisions/%s" % UNKNOWN,
        "/api/v1/analytics/kpis/%s" % UNKNOWN,
        "/api/v1/webhooks/%s/deliveries" % UNKNOWN,
        "/api/v1/report-schedules/%s/deliveries" % UNKNOWN,
        "/api/v1/members/%s/suspend" % UNKNOWN,
    ],
)
def test_an_unknown_id_is_a_404_or_a_400_and_never_a_500(api_client, tenant_a, path):
    response = api_client.get(path, headers=tenant_a) if "suspend" not in path else api_client.post(
        path, headers=tenant_a
    )
    assert response.status_code in (400, 404, 405), path + " returned " + str(response.status_code)


def test_a_malformed_uuid_is_a_validation_error(api_client, tenant_a):
    response = api_client.get("/api/v1/decisions/not-a-uuid", headers=tenant_a)
    assert response.status_code == 422


# --- bodies that are the wrong shape ----------------------------------------


def test_a_decision_without_a_title_is_refused(api_client, tenant_a):
    response = api_client.post(
        "/api/v1/decisions", headers=tenant_a, json={"summary": "no title", "payload": {}}
    )
    assert response.status_code == 422


def test_a_decision_with_a_number_for_a_title_is_refused(api_client, tenant_a):
    response = api_client.post(
        "/api/v1/decisions", headers=tenant_a, json={"title": 12345, "summary": "s", "payload": {}}
    )
    assert response.status_code == 422


def test_a_body_that_is_not_json_is_refused(api_client, tenant_a):
    response = api_client.post(
        "/api/v1/decisions",
        headers={**tenant_a, "Content-Type": "application/json"},
        content=b"{not json",
    )
    assert response.status_code == 422


def test_a_key_without_a_name_is_refused(api_client, tenant_a):
    response = api_client.post("/api/v1/api-keys", headers=tenant_a, json={"scope": "read"})
    assert response.status_code == 422


def test_a_key_with_an_invented_scope_is_refused(api_client, tenant_a):
    response = api_client.post(
        "/api/v1/api-keys", headers=tenant_a, json={"name": "x", "scope": "everything"}
    )
    assert response.status_code == 400


def test_a_webhook_with_no_events_is_refused(api_client, tenant_a):
    response = api_client.post(
        "/api/v1/webhooks", headers=tenant_a, json={"url": "https://93.184.216.34/hook", "events": []}
    )
    assert response.status_code == 400


def test_a_schedule_with_a_zero_interval_is_refused(api_client, tenant_a):
    response = api_client.post(
        "/api/v1/report-schedules",
        headers=tenant_a,
        json={"report_id": UNKNOWN, "recipients": ["a@b.test"], "interval_hours": 0},
    )
    assert response.status_code == 422


def test_an_upload_with_no_file_is_refused(api_client, tenant_a):
    response = api_client.post("/api/v1/data/datasets", headers=tenant_a, data={"name": "nothing"})
    assert response.status_code == 422


# --- methods that do not exist ----------------------------------------------


def test_a_method_that_is_not_offered_is_405(api_client, tenant_a):
    response = api_client.delete("/api/v1/decisions", headers=tenant_a)
    assert response.status_code == 405


def test_a_route_that_does_not_exist_is_404(api_client, tenant_a):
    response = api_client.get("/api/v1/no-such-group/no-such-route", headers=tenant_a)
    assert response.status_code == 404


# --- another organisation's resource ----------------------------------------


def test_another_organisations_dataset_is_not_readable(api_client, tenant_a, tenant_b, dataset_a):
    response = api_client.get("/api/v1/data/datasets/%s" % dataset_a["id"], headers=tenant_b)
    assert response.status_code == 404
    assert dataset_a["name"] not in response.text


def test_another_organisations_dataset_cannot_be_profiled(api_client, tenant_b, dataset_a):
    response = api_client.get("/api/v1/data/datasets/%s/profile" % dataset_a["id"], headers=tenant_b)
    assert response.status_code == 404


def test_deleting_a_dataset_needs_a_session_and_the_permission(api_client, tenant_a, dataset_a):
    """Datasets can now be deleted, so the delete itself must be guarded.

    Phase 3 added the route at Hema's request; what used to be "there is no
    delete" is now "the delete is authorised, recorded and scoped".
    """

    # 401 without a session; 403 when the request rides on the test client's
    # cookies but carries no CSRF token. Either way it must be refused.
    anonymous = api_client.delete("/api/v1/data/datasets/%s" % dataset_a["id"])
    assert anonymous.status_code in (401, 403), anonymous.text

    still_there = api_client.get("/api/v1/data/datasets/%s" % dataset_a["id"], headers=tenant_a)
    assert still_there.status_code == 200, "an unauthorised delete must not remove anything"


def test_another_organisations_decision_is_not_readable(api_client, tenant_a, tenant_b):
    created = api_client.post(
        "/api/v1/decisions",
        headers=tenant_a,
        json={"kind": "restock", "title": "A only", "summary": "s", "payload": {"quantity": 1}},
    )
    assert created.status_code == 201, created.text
    response = api_client.get("/api/v1/decisions/%s" % created.json()["id"], headers=tenant_b)
    assert response.status_code == 404


def test_another_organisations_decision_cannot_be_approved(api_client, tenant_a, tenant_b):
    created = api_client.post(
        "/api/v1/decisions",
        headers=tenant_a,
        json={"kind": "restock", "title": "A only", "summary": "s", "payload": {"quantity": 1}},
    ).json()
    response = api_client.post(
        "/api/v1/decisions/%s/approve" % created["id"], headers=tenant_b, json={}
    )
    assert response.status_code == 404


def test_another_organisations_api_key_cannot_be_revoked(api_client, tenant_a, tenant_b):
    created = api_client.post(
        "/api/v1/api-keys", headers=tenant_a, json={"name": "A key", "scope": "read"}
    ).json()
    response = api_client.delete("/api/v1/api-keys/%s" % created["key"]["id"], headers=tenant_b)
    assert response.status_code == 404


def test_another_organisations_member_cannot_be_suspended(api_client, tenant_a, tenant_b):
    mine = api_client.get("/api/v1/members", headers=tenant_a).json()
    target = [member for member in mine if member["role_slug"] == "owner"][0]
    response = api_client.post("/api/v1/members/%s/suspend" % target["user_id"], headers=tenant_b)
    assert response.status_code == 404


def test_another_organisations_webhook_cannot_be_deleted(api_client, tenant_a, tenant_b):
    created = api_client.post(
        "/api/v1/webhooks",
        headers=tenant_a,
        json={"url": "https://93.184.216.34/hook", "events": ["decision.approved"]},
    ).json()
    response = api_client.delete("/api/v1/webhooks/%s" % created["webhook"]["id"], headers=tenant_b)
    assert response.status_code == 404


def test_another_organisations_notifications_are_not_listed(api_client, tenant_a, tenant_b):
    api_client.post(
        "/api/v1/decisions",
        headers=tenant_a,
        json={"kind": "restock", "title": "A only", "summary": "s", "payload": {"quantity": 1}},
    )
    a_items = api_client.get("/api/v1/notifications", headers=tenant_a).json()
    b_items = api_client.get("/api/v1/notifications", headers=tenant_b).json()
    assert len(a_items) == 1
    assert b_items == []


def test_another_organisations_alerts_are_not_listed(api_client, tenant_a, tenant_b, dataset_a):
    kpi = api_client.post(
        "/api/v1/analytics/kpis",
        headers=tenant_a,
        json={
            "dataset_id": dataset_a["id"],
            "name": "Revenue",
            "spec": {"metric": "revenue", "aggregation": "sum"},
            "target": 900,
            "direction": "higher_is_better",
            "warning_at": 800,
            "critical_at": 700,
        },
    )
    assert kpi.status_code == 201, kpi.text
    api_client.post("/api/v1/alerts/sweep", headers=tenant_a)
    assert len(api_client.get("/api/v1/alerts/events", headers=tenant_a).json()) == 1
    assert api_client.get("/api/v1/alerts/events", headers=tenant_b).json() == []
