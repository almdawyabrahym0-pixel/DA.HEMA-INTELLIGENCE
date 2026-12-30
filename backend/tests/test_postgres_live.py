"""The suite against a real PostgreSQL server, not SQLite.

Nothing here runs by default: the module skips unless ``DAHEMA_TEST_POSTGRES_URL``
points at a server, and the CI job ``postgres`` provides one. It exists because
SQLite and PostgreSQL disagree in ways the SQLite suite cannot see: foreign keys
are enforced differently, a UUID comes back as a UUID object rather than a
string, ``JSON`` columns behave differently, and a migration that compiles is
not the same as a migration that runs.

    DAHEMA_TEST_POSTGRES_URL=postgresql://user:pass@host:5432/dahema_test \\
        python -m pytest backend/tests/test_postgres_live.py -v

The tests create their own accounts and organisations with unique addresses, so
the same database can be used for repeated runs without cleaning it out first.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest

POSTGRES_URL = os.environ.get("DAHEMA_TEST_POSTGRES_URL", "").strip()

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set DAHEMA_TEST_POSTGRES_URL to run the suite against a real PostgreSQL server",
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PASSWORD = "correct horse battery"


@pytest.fixture(scope="module")
def engine():
    from alembic import command
    from alembic.config import Config

    from app.core.config import Settings
    from app.db.engine import build_engine

    built = build_engine(Settings(_env_file=None, database_url=POSTGRES_URL))
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", POSTGRES_URL)
    with built.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")

    # The roles and permissions a new organisation is built on. The start
    # script runs this on a real install; the tests do it here.
    from sqlalchemy.orm import sessionmaker

    from app.modules.identity.seed import seed_reference_data

    with sessionmaker(bind=built)() as session:
        seed_reference_data(session)
        session.commit()

    yield built
    built.dispose()


@pytest.fixture()
def client(engine):
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker

    from app.core.config import Settings
    from app.main import create_app

    settings = Settings(
        _env_file=None, environment="test", log_level="WARNING", database_url=POSTGRES_URL
    )
    application = create_app(settings)
    application.state.engine = engine
    application.state.session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with TestClient(application) as test_client:
        yield test_client


@pytest.fixture()
def owner(client):
    """A brand new organisation, created through the real sign-up route."""

    suffix = uuid.uuid4().hex[:10]
    email = f"pg-{suffix}@example.test"
    response = client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Postgres Owner",
            "email": email,
            "password": PASSWORD,
            "organization_name": f"PG Co {suffix}",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    return {"email": email, "password": PASSWORD, "token": body["access_token"]}


def _headers(owner) -> dict[str, str]:
    return {"Authorization": "Bearer " + owner["token"]}


SALES = (
    "date,region,revenue,units\n"
    "2026-01-01,Cairo,1200,12\n"
    "2026-02-01,Cairo,1500,15\n"
    "2026-03-01,Giza,1800,18\n"
    "2026-04-01,Giza,1600,16\n"
    "2026-05-01,Cairo,2100,21\n"
    "2026-06-01,Cairo,2400,24\n"
)


def test_the_schema_is_there_and_the_driver_is_postgres(client, engine):
    from sqlalchemy import text

    assert engine.dialect.name == "postgresql"
    with engine.connect() as connection:
        version = connection.execute(text("select version()")).scalar_one()
        tables = connection.execute(
            text("select count(*) from information_schema.tables where table_schema = 'public'")
        ).scalar_one()
    assert "PostgreSQL" in version
    assert tables >= 37


def test_sign_in_works_on_postgres(client, owner):
    me = client.get("/api/v1/auth/me", headers=_headers(owner))
    assert me.status_code == 200
    assert me.json()["email"] == owner["email"]
    # A UUID comes back as a UUID object from psycopg2; the API still answers
    # with a string, which is the difference this test is here to catch.
    assert isinstance(me.json()["organization_id"], str)


def test_an_import_analytics_and_a_forecast_run_on_postgres(client, owner):
    upload = client.post(
        "/api/v1/data/datasets",
        headers=_headers(owner),
        files={"file": ("sales.csv", SALES.encode(), "text/csv")},
        data={"name": "Postgres sales"},
    )
    assert upload.status_code == 201, upload.text
    dataset = upload.json()
    dataset_id = dataset["id"]
    assert dataset["rows"] == 6

    dashboard = client.get(
        f"/api/v1/data/datasets/{dataset_id}/dashboard", headers=_headers(owner)
    )
    assert dashboard.status_code == 200, dashboard.text
    body = dashboard.json()
    assert body["numeric_totals"], "a mapped dataset must produce at least one figure"
    assert body["measure_column"], "the measure column has to be detected on PostgreSQL too"

    forecast = client.get(
        f"/api/v1/data/datasets/{dataset_id}/forecast", headers=_headers(owner)
    )
    assert forecast.status_code == 200, forecast.text
    body = forecast.json()
    # The shape of a forecast answer: what was forecast, with which model, and
    # the error it was scored on. A history too short to score says so instead.
    assert body.get("measure")
    assert "model" in body or body.get("available") is False or body.get("note")


def test_a_report_and_its_pdf_are_written_on_postgres(client, owner):
    upload = client.post(
        "/api/v1/data/datasets",
        headers=_headers(owner),
        files={"file": ("sales.csv", SALES.encode(), "text/csv")},
        data={"name": "Postgres report"},
    )
    dataset_id = upload.json()["id"]
    report = client.post(
        "/api/v1/reports",
        headers=_headers(owner),
        json={"name": "Postgres report", "dataset_id": dataset_id},
    )
    assert report.status_code == 201, report.text
    report_id = report.json()["id"]

    pdf = client.get(f"/api/v1/reports/{report_id}/download.pdf", headers=_headers(owner))
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"


def test_a_decision_is_proposed_and_approved_on_postgres(client, owner):
    proposed = client.post(
        "/api/v1/decisions",
        headers=_headers(owner),
        json={
            "kind": "restock",
            "title": "Reorder coffee",
            "summary": "Stock covers three days.",
            "payload": {"items": [{"sku": "COF-1", "quantity": 12}]},
        },
    )
    assert proposed.status_code == 201, proposed.text
    decision_id = proposed.json()["id"]

    approved = client.post(
        f"/api/v1/decisions/{decision_id}/approve",
        headers=_headers(owner),
        json={"note": "go ahead"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"

    # Decided once: a second attempt is refused rather than silently repeated.
    again = client.post(
        f"/api/v1/decisions/{decision_id}/approve", headers=_headers(owner), json={}
    )
    assert again.status_code == 409


def test_two_organisations_stay_apart_on_postgres(client, owner):
    suffix = uuid.uuid4().hex[:10]
    other = client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Other Owner",
            "email": f"pg-other-{suffix}@example.test",
            "password": PASSWORD,
            "organization_name": f"Other Co {suffix}",
        },
    )
    assert other.status_code == 201, other.text
    other_headers = {"Authorization": "Bearer " + other.json()["access_token"]}

    upload = client.post(
        "/api/v1/data/datasets",
        headers=_headers(owner),
        files={"file": ("sales.csv", SALES.encode(), "text/csv")},
        data={"name": "Private"},
    )
    dataset_id = upload.json()["id"]

    assert client.get(f"/api/v1/data/datasets/{dataset_id}", headers=other_headers).status_code == 404
    assert client.get("/api/v1/data/datasets", headers=other_headers).json()["count"] == 0


def test_a_rate_limit_counter_is_written_and_read_on_postgres(client, owner):
    """The counter table is plain SQL, so it is worth seeing it work here."""

    from sqlalchemy import text

    # The sign-up left a CSRF cookie behind; a fresh sign-in form is a fresh
    # browser, so the cookie goes before the attempts are counted.
    client.cookies.clear()
    codes = []
    for _ in range(11):
        codes.append(
            client.post(
                "/api/v1/auth/login",
                json={"email": owner["email"], "password": "definitely wrong"},
            ).status_code
        )
    assert codes[-1] == 429

    from app.core.config import Settings
    from app.db.engine import build_engine

    engine = build_engine(Settings(_env_file=None, database_url=POSTGRES_URL))
    with engine.connect() as connection:
        stored = connection.execute(
            text("select count(*) from rate_limit_hits where key like '%login%'")
        ).scalar_one()
    engine.dispose()
    assert stored >= 1
