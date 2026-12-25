"""Database sources: registration, encrypted credentials, a bounded read.

The tests run against a real SQLite database file, so the whole path is
exercised end to end: encrypt the credential, open a connection, bound the
read, profile the rows and store a dataset. The PostgreSQL and MySQL paths
share that code and differ only in the driver and the URL.
"""

from __future__ import annotations

import sqlite3

import pytest

from app.core.credentials import CredentialError, decrypt, encrypt
from app.modules.identity.auth import create_organization, create_user


@pytest.fixture(autouse=True)
def a_secret_key(monkeypatch):
    """Every deployment has a secret key; a test environment must too.

    One deployment test empties the setting to prove the app refuses to start
    without it, and settings are cached, so without this the sources tests
    would inherit an empty key depending on the order they run in.
    """

    from app.core.config import get_settings

    settings = get_settings()
    if not settings.secret_key:
        monkeypatch.setattr(settings, "secret_key", "test-secret-key-for-sources", raising=False)
    yield


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(
        session, email="sources@data.test", full_name="Source Owner", password="correct horse battery"
    )
    create_organization(session, name="Source Co", slug="source-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "sources@data.test", "password": "correct horse battery"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def sqlite_source(tmp_path):
    path = tmp_path / "erp.db"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE orders (id INTEGER, item TEXT, units INTEGER, revenue REAL)")
    connection.executemany(
        "INSERT INTO orders VALUES (?, ?, ?, ?)",
        [(1, "A", 3, 30.0), (2, "B", 5, 50.0), (3, "C", 2, 20.0)],
    )
    connection.commit()
    connection.close()
    return str(path)


def test_the_password_is_encrypted_and_can_be_read_back():
    stored = encrypt("deployment-secret", "hunter2")
    assert "hunter2" not in stored
    assert decrypt("deployment-secret", stored) == "hunter2"


def test_a_different_secret_key_cannot_read_the_credential():
    stored = encrypt("first-secret", "hunter2")
    with pytest.raises(CredentialError):
        decrypt("second-secret", stored)


def test_a_source_is_registered_without_returning_the_password(api_client, owner_headers, sqlite_source):
    response = api_client.post(
        "/api/v1/data/sources",
        headers=owner_headers,
        json={"name": "ERP", "kind": "sqlite", "database": sqlite_source, "password": "hunter2"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["name"] == "ERP"
    assert body["kind"] == "sqlite"
    assert "hunter2" not in response.text
    assert "password" not in body


def test_testing_a_source_records_what_happened(api_client, owner_headers, sqlite_source):
    created = api_client.post(
        "/api/v1/data/sources",
        headers=owner_headers,
        json={"name": "ERP", "kind": "sqlite", "database": sqlite_source},
    ).json()
    result = api_client.post(
        "/api/v1/data/sources/%s/test" % created["id"], headers=owner_headers
    )
    assert result.status_code == 200, result.text
    assert result.json()["ok"] is True
    listed = api_client.get("/api/v1/data/sources", headers=owner_headers).json()
    assert listed["sources"][0]["last_test_ok"] is True


def test_a_pull_reads_a_table_into_a_dataset(api_client, owner_headers, sqlite_source):
    created = api_client.post(
        "/api/v1/data/sources",
        headers=owner_headers,
        json={"name": "ERP", "kind": "sqlite", "database": sqlite_source},
    ).json()
    response = api_client.post(
        "/api/v1/data/sources/%s/pull" % created["id"],
        headers=owner_headers,
        json={"table": "orders", "name": "Orders from ERP"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["name"] == "Orders from ERP"
    assert body["rows"] == 3
    assert body["columns"] == 4


def test_a_pull_applies_the_row_limit_in_the_query(api_client, owner_headers, sqlite_source):
    created = api_client.post(
        "/api/v1/data/sources",
        headers=owner_headers,
        json={"name": "ERP", "kind": "sqlite", "database": sqlite_source},
    ).json()
    response = api_client.post(
        "/api/v1/data/sources/%s/pull" % created["id"],
        headers=owner_headers,
        json={"table": "orders", "max_rows": 2},
    )
    assert response.status_code == 201, response.text
    assert response.json()["rows"] == 2


def test_a_writing_statement_is_refused(api_client, owner_headers, sqlite_source):
    created = api_client.post(
        "/api/v1/data/sources",
        headers=owner_headers,
        json={"name": "ERP", "kind": "sqlite", "database": sqlite_source},
    ).json()
    response = api_client.post(
        "/api/v1/data/sources/%s/pull" % created["id"],
        headers=owner_headers,
        json={"query": "DELETE FROM orders"},
    )
    assert response.status_code == 422
    assert "read only" in response.text.lower() or "never writes" in response.text


def test_two_statements_are_refused(api_client, owner_headers, sqlite_source):
    created = api_client.post(
        "/api/v1/data/sources",
        headers=owner_headers,
        json={"name": "ERP", "kind": "sqlite", "database": sqlite_source},
    ).json()
    response = api_client.post(
        "/api/v1/data/sources/%s/pull" % created["id"],
        headers=owner_headers,
        json={"query": "SELECT 1; SELECT 2"},
    )
    assert response.status_code == 422


def test_a_source_from_another_organisation_is_not_visible(api_client, session, seeded, sqlite_source):
    first = create_user(session, email="a@source.test", full_name="A", password="correct horse battery")
    create_organization(session, name="A Co", slug="a-co", owner=first)
    session.commit()
    headers_a = {
        "Authorization": "Bearer "
        + api_client.post("/api/v1/auth/login", json={"email": "a@source.test", "password": "correct horse battery"}).json()["access_token"]
    }
    created = api_client.post(
        "/api/v1/data/sources",
        headers=headers_a,
        json={"name": "A ERP", "kind": "sqlite", "database": sqlite_source},
    ).json()

    second = create_user(session, email="b@source.test", full_name="B", password="correct horse battery")
    create_organization(session, name="B Co", slug="b-co", owner=second)
    session.commit()
    headers_b = {
        "Authorization": "Bearer "
        + api_client.post("/api/v1/auth/login", json={"email": "b@source.test", "password": "correct horse battery"}).json()["access_token"]
    }
    assert api_client.get("/api/v1/data/sources", headers=headers_b).json()["count"] == 0
    assert api_client.post("/api/v1/data/sources/%s/test" % created["id"], headers=headers_b).status_code == 404


def test_an_unreachable_host_is_reported_not_raised(api_client, owner_headers):
    created = api_client.post(
        "/api/v1/data/sources",
        headers=owner_headers,
        json={"name": "PG", "kind": "postgresql", "host": "127.0.0.1", "port": 1, "database": "x"},
    ).json()
    result = api_client.post("/api/v1/data/sources/%s/test" % created["id"], headers=owner_headers)
    assert result.status_code == 200
    assert result.json()["ok"] is False
    assert result.json()["message"]

def test_a_missing_secret_key_is_refused_plainly(api_client, owner_headers, sqlite_source, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "secret_key", "", raising=False)
    response = api_client.post(
        "/api/v1/data/sources",
        headers=owner_headers,
        json={"name": "ERP", "kind": "sqlite", "database": sqlite_source, "password": "hunter2"},
    )
    assert response.status_code == 422
    assert "secret key" in response.text
