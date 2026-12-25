"""Alerts from KPI levels.

The rules: a sweep measures each KPI through the same code the analytics page
uses, raises only what is at warning or critical, does not raise the same
breach twice while it is open, notifies the people who can act, and keeps an
acknowledged alert as history.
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
    user = create_user(session, email="alert@data.test", full_name="Alert Owner", password="correct horse battery")
    create_organization(session, name="Alert Co", slug="alert-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "alert@data.test", "password": "correct horse battery"}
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


def _kpi(api_client, headers, dataset_id, **overrides):
    body = {
        "dataset_id": dataset_id,
        "name": "Revenue",
        "spec": {"metric": "revenue", "aggregation": "sum"},
        "target": 100,
        "direction": "higher_is_better",
    }
    body.update(overrides)
    response = api_client.post("/api/v1/analytics/kpis", headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def test_a_kpi_on_target_raises_nothing(api_client, owner_headers, dataset):
    _kpi(api_client, owner_headers, dataset["id"])
    result = api_client.post("/api/v1/alerts/sweep", headers=owner_headers)
    assert result.status_code == 200, result.text
    assert result.json()["checked"] == 1
    assert result.json()["raised"] == []


def test_a_kpi_below_its_warning_level_raises_one_alert(api_client, owner_headers, dataset):
    _kpi(api_client, owner_headers, dataset["id"], target=200, warning_at=150, critical_at=50)
    result = api_client.post("/api/v1/alerts/sweep", headers=owner_headers).json()
    assert len(result["raised"]) == 1
    alert = result["raised"][0]
    assert alert["level"] == "warning"
    assert alert["observed_value"] == 100.0
    assert alert["target"] == 200
    events = api_client.get("/api/v1/alerts/events", headers=owner_headers).json()
    assert len(events) == 1
    assert events[0]["state"] == "open"
    assert "Revenue is warning" in events[0]["message"]


def test_a_breach_already_open_is_not_raised_again(api_client, owner_headers, dataset):
    _kpi(api_client, owner_headers, dataset["id"], target=200, warning_at=150, critical_at=50)
    api_client.post("/api/v1/alerts/sweep", headers=owner_headers)
    second = api_client.post("/api/v1/alerts/sweep", headers=owner_headers).json()
    assert second["raised"] == []
    assert second["skipped"][0]["reason"] == "already open"
    assert len(api_client.get("/api/v1/alerts/events", headers=owner_headers).json()) == 1


def test_a_critical_kpi_raises_at_the_critical_level(api_client, owner_headers, dataset):
    _kpi(api_client, owner_headers, dataset["id"], target=400, warning_at=300, critical_at=200)
    result = api_client.post("/api/v1/alerts/sweep", headers=owner_headers).json()
    assert result["raised"][0]["level"] == "critical"


def test_the_people_who_can_act_are_notified(api_client, owner_headers, dataset):
    _kpi(api_client, owner_headers, dataset["id"], target=200, warning_at=150, critical_at=50)
    api_client.post("/api/v1/alerts/sweep", headers=owner_headers)
    notifications = api_client.get("/api/v1/notifications", headers=owner_headers).json()
    assert len(notifications) == 1
    assert notifications[0]["kind"] == "kpi_alert"
    assert "warning" in notifications[0]["subject"]


def test_acknowledging_an_alert_keeps_it_as_history(api_client, owner_headers, dataset):
    _kpi(api_client, owner_headers, dataset["id"], target=200, warning_at=150, critical_at=50)
    api_client.post("/api/v1/alerts/sweep", headers=owner_headers)
    alert = api_client.get("/api/v1/alerts/events", headers=owner_headers).json()[0]
    response = api_client.post(
        "/api/v1/alerts/events/%s/acknowledge" % alert["id"], headers=owner_headers
    )
    assert response.status_code == 200, response.text
    assert response.json()["state"] == "acknowledged"
    assert response.json()["acknowledged_at"] is not None
    assert api_client.get("/api/v1/alerts/events", headers=owner_headers).json()[0]["state"] == "acknowledged"


def test_acknowledging_lets_a_later_breach_raise_again(api_client, owner_headers, dataset):
    _kpi(api_client, owner_headers, dataset["id"], target=200, warning_at=150, critical_at=50)
    api_client.post("/api/v1/alerts/sweep", headers=owner_headers)
    alert = api_client.get("/api/v1/alerts/events", headers=owner_headers).json()[0]
    api_client.post("/api/v1/alerts/events/%s/acknowledge" % alert["id"], headers=owner_headers)
    again = api_client.post("/api/v1/alerts/sweep", headers=owner_headers).json()
    assert len(again["raised"]) == 1
    assert len(api_client.get("/api/v1/alerts/events", headers=owner_headers).json()) == 2
