"""Scheduled synchronisation: a source read that repeats into one dataset.

The tests drive the schedule directly rather than waiting for the worker
thread, so what is asserted is the behaviour a schedule has: it reads once when
created, it replaces the dataset's rows when it runs again, it records a failure
with its reason, and it always sets the next time it is due.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from app.modules.identity.auth import create_organization, create_user


@pytest.fixture(autouse=True)
def a_secret_key(monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    if not settings.secret_key:
        monkeypatch.setattr(settings, "secret_key", "test-secret-key-for-sync", raising=False)
    yield


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(
        session, email="sync@data.test", full_name="Sync Owner", password="correct horse battery"
    )
    create_organization(session, name="Sync Co", slug="sync-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "sync@data.test", "password": "correct horse battery"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def sqlite_source(tmp_path):
    path = tmp_path / "erp.db"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE orders (id INTEGER, item TEXT, units INTEGER)")
    connection.executemany("INSERT INTO orders VALUES (?,?,?)", [(1, "A", 3), (2, "B", 5)])
    connection.commit()
    connection.close()
    return str(path)


def _source(api_client, headers, path):
    return api_client.post(
        "/api/v1/data/sources",
        headers=headers,
        json={"name": "ERP", "kind": "sqlite", "database": path},
    ).json()


def test_creating_a_schedule_reads_once_and_sets_the_next_run(api_client, owner_headers, sqlite_source):
    source = _source(api_client, owner_headers, sqlite_source)
    response = api_client.post(
        "/api/v1/data/sync",
        headers=owner_headers,
        json={"source_id": source["id"], "table": "orders", "interval_minutes": 60, "name": "Orders sync"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["last_status"] == "ok"
    assert "2 rows" in body["last_message"]
    assert body["next_run_at"]
    assert body["interval_minutes"] == 60


def test_a_due_schedule_replaces_the_rows_and_records_a_second_run(
    api_client, owner_headers, sqlite_source, session
):
    from app.modules.data.models import SyncSchedule
    from app.modules.data.sync import run_due

    source = _source(api_client, owner_headers, sqlite_source)
    created = api_client.post(
        "/api/v1/data/sync",
        headers=owner_headers,
        json={"source_id": source["id"], "table": "orders", "interval_minutes": 60},
    ).json()

    # make it due, and add a row at the source
    schedule = session.get(SyncSchedule, __import__("uuid").UUID(created["id"]))
    schedule.next_run_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    session.commit()

    connection = sqlite3.connect(sqlite_source)
    connection.execute("INSERT INTO orders VALUES (3, 'C', 7)")
    connection.commit()
    connection.close()

    results = run_due(session)
    session.commit()
    assert results and results[0]["ok"] is True

    detail = api_client.get("/api/v1/data/datasets/%s" % created["dataset_id"], headers=owner_headers).json()
    assert detail["rows"] == 3, "the dataset follows the source instead of accumulating"

    quality = api_client.get("/api/v1/data/quality", headers=owner_headers).json()
    row = [item for item in quality["datasets"] if item["dataset_id"] == created["dataset_id"]][0]
    assert len(row["history"]) == 2


def test_a_failing_run_is_recorded_with_its_reason(api_client, owner_headers, sqlite_source, session):
    from app.modules.data.models import SyncSchedule
    from app.modules.data.sync import run_due
    import uuid

    source = _source(api_client, owner_headers, sqlite_source)
    created = api_client.post(
        "/api/v1/data/sync",
        headers=owner_headers,
        json={"source_id": source["id"], "table": "orders", "interval_minutes": 60},
    ).json()

    schedule = session.get(SyncSchedule, uuid.UUID(created["id"]))
    schedule.table_name = "table_that_does_not_exist"
    schedule.next_run_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    session.commit()

    run_due(session)
    session.commit()
    listed = api_client.get("/api/v1/data/sync", headers=owner_headers).json()["schedules"][0]
    assert listed["last_status"] == "failed"
    assert listed["last_message"]
    assert listed["next_run_at"], "a failed run must still schedule the next attempt"


def test_run_now_is_available_without_waiting_for_the_clock(api_client, owner_headers, sqlite_source):
    source = _source(api_client, owner_headers, sqlite_source)
    created = api_client.post(
        "/api/v1/data/sync",
        headers=owner_headers,
        json={"source_id": source["id"], "table": "orders", "interval_minutes": 1440},
    ).json()
    response = api_client.post("/api/v1/data/sync/%s/run" % created["id"], headers=owner_headers)
    assert response.status_code == 200, response.text
    assert response.json()["ok"] is True


def test_a_schedule_can_be_deleted(api_client, owner_headers, sqlite_source):
    source = _source(api_client, owner_headers, sqlite_source)
    created = api_client.post(
        "/api/v1/data/sync",
        headers=owner_headers,
        json={"source_id": source["id"], "table": "orders"},
    ).json()
    assert api_client.delete("/api/v1/data/sync/%s" % created["id"], headers=owner_headers).status_code == 204
    assert api_client.get("/api/v1/data/sync", headers=owner_headers).json()["count"] == 0


def test_the_worker_pass_runs_a_due_schedule(api_client, owner_headers, sqlite_source, session):
    from app.core.worker import run_once
    from app.modules.data.models import SyncSchedule
    import uuid

    source = _source(api_client, owner_headers, sqlite_source)
    created = api_client.post(
        "/api/v1/data/sync",
        headers=owner_headers,
        json={"source_id": source["id"], "table": "orders", "interval_minutes": 60},
    ).json()
    schedule = session.get(SyncSchedule, uuid.UUID(created["id"]))
    schedule.next_run_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    session.commit()

    from sqlalchemy.orm import sessionmaker

    factory = sessionmaker(bind=session.get_bind())
    results = run_once(factory)
    assert results and results[0]["ok"] is True
