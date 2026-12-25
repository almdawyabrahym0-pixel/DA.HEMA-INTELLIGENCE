"""Scheduled report delivery: the stored report, on an interval, with a record.

The rules: a schedule needs a real report in the same organisation and at least
one address, a run with no transport still records and still says why, the next
run is computed from when the run happened so a stopped worker does not fire a
backlog, and the worker's pass picks up what is due.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.modules.identity.auth import create_organization, create_user

CSV = b"date,item,units,revenue\n2026-01-01,A,3,30\n2026-01-02,B,5,50\n"


def _login(api_client, email: str, password: str) -> dict:
    response = api_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(session, email="plan@data.test", full_name="Plan Owner", password="correct horse battery")
    create_organization(session, name="Plan Co", slug="plan-co", owner=user)
    session.commit()
    return _login(api_client, "plan@data.test", "correct horse battery")


@pytest.fixture()
def report(api_client, owner_headers):
    dataset = api_client.post(
        "/api/v1/data/datasets",
        headers=owner_headers,
        files={"file": ("sales.csv", CSV, "text/csv")},
        data={"name": "Sales"},
    ).json()
    created = api_client.post(
        "/api/v1/reports",
        headers=owner_headers,
        json={"dataset_id": dataset["id"], "name": "Weekly sales"},
    )
    assert created.status_code in (200, 201), created.text
    return created.json()


def _schedule(api_client, headers, report_id, **overrides):
    body = {"report_id": report_id, "name": "Weekly sales", "recipients": ["boss@plan.test"], "interval_hours": 24}
    body.update(overrides)
    return api_client.post("/api/v1/report-schedules", headers=headers, json=body)


def test_a_report_can_be_scheduled(api_client, owner_headers, report):
    response = _schedule(api_client, owner_headers, report["id"])
    assert response.status_code == 201, response.text
    schedule = response.json()
    assert schedule["recipients"] == ["boss@plan.test"]
    assert schedule["next_run_at"] is not None
    listed = api_client.get("/api/v1/report-schedules", headers=owner_headers).json()
    assert len(listed) == 1


def test_a_schedule_with_no_valid_address_is_refused(api_client, owner_headers, report):
    response = _schedule(api_client, owner_headers, report["id"], recipients=["not-an-address"])
    assert response.status_code == 400
    assert "valid email" in response.text


def test_an_unknown_report_is_refused(api_client, owner_headers):
    response = _schedule(api_client, owner_headers, str(uuid.uuid4()))
    assert response.status_code == 400
    assert "No report" in response.text


def test_a_run_with_no_transport_records_the_reason(api_client, owner_headers, report):
    schedule = _schedule(api_client, owner_headers, report["id"]).json()
    response = api_client.post(
        "/api/v1/report-schedules/%s/run-now" % schedule["id"], headers=owner_headers
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "not_configured"
    assert "not configured" in (body["error"] or "").lower()
    history = api_client.get(
        "/api/v1/report-schedules/%s/deliveries" % schedule["id"], headers=owner_headers
    ).json()
    assert len(history) == 1
    assert history[0]["status"] == "not_configured"


def test_the_next_run_moves_from_the_moment_it_ran(api_client, owner_headers, report, session):
    from sqlalchemy import select

    from app.modules.delivery.models import ReportSchedule
    from app.modules.delivery.service import run_schedule

    schedule = _schedule(api_client, owner_headers, report["id"]).json()
    row = session.scalars(select(ReportSchedule)).first()
    moment = datetime(2026, 3, 1, 9, 0, tzinfo=timezone.utc)
    run_schedule(session, row, now=moment)
    session.commit()
    session.refresh(row)
    assert row.last_run_at.replace(tzinfo=timezone.utc) == moment
    assert row.next_run_at.replace(tzinfo=timezone.utc) == moment + timedelta(hours=24)
    assert row.last_status == "not_configured"


def test_the_worker_runs_only_what_is_due(api_client, owner_headers, report, session, migrated_engine):
    from sqlalchemy import select
    from sqlalchemy.orm import sessionmaker

    from app.core.worker import run_once
    from app.modules.delivery.models import ReportDelivery, ReportSchedule

    schedule = _schedule(api_client, owner_headers, report["id"]).json()
    factory = sessionmaker(bind=migrated_engine, expire_on_commit=False)
    first = run_once(factory)
    assert not [item for item in first if item.get("schedule_id") == schedule["id"]]
    row = session.scalars(select(ReportSchedule)).first()
    row.next_run_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    session.commit()
    second = run_once(factory)
    assert [item for item in second if item.get("schedule_id") == schedule["id"]]
    check = sessionmaker(bind=migrated_engine, expire_on_commit=False)()
    try:
        assert len(list(check.scalars(select(ReportDelivery)))) == 1
    finally:
        check.close()
