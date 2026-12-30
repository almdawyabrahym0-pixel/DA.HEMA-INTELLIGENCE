"""Shared test fixtures.

Every test runs against a throwaway SQLite file, never the development
database.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture(autouse=True)
def _empty_rate_limiters():
    """Every test starts with empty counters.

    The limiters are process-wide on purpose, so without this one test that
    exhausts a policy would make the next one fail for a reason that has
    nothing to do with what it is testing.
    """

    from app.core.ratelimit import clear_all

    clear_all()
    yield
    clear_all()


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        log_level="WARNING",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
    )


def sign_in_for_pages(api_client, session):
    """Give the test client a real session, for tests that read a signed-in page.

    Internal pages are now refused by the server without a session (QA-011), so
    a test that wants to read one has to sign in first, exactly like a person.
    """

    from app.modules.identity.auth import create_organization, create_user
    from app.modules.identity.seed import seed_reference_data

    # The roles have to exist before anybody can be made an owner of anything.
    seed_reference_data(session)
    user = create_user(
        session,
        email="page-reader@test.local",
        full_name="Page Reader",
        password="correct horse battery",
    )
    create_organization(session, name="Page Co", slug="page-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login",
        json={"email": "page-reader@test.local", "password": "correct horse battery"},
    )
    assert response.status_code == 200, response.text
    return api_client


def _browser_like(client):
    """Make the test client behave like the page: echo the CSRF cookie.

    A sign-in must send back the value of the ``dahema_csrf`` cookie the
    sign-in page handed out (BUG-QA-005). A real browser does that from the
    page's own script; the tests post straight to the endpoint, so the client
    is wrapped to add the header the page would have added.
    """

    original = client.request

    def request(method, url, **kwargs):
        headers = dict(kwargs.pop("headers", None) or {})
        if str(url).endswith("/api/v1/auth/login") and "X-CSRF-Token" not in headers:
            token = client.cookies.get("dahema_csrf")
            if token:
                headers["X-CSRF-Token"] = token
        return original(method, url, headers=headers, **kwargs)

    client.request = request
    return client


@pytest.fixture()
def app(settings: Settings):
    return create_app(settings)


@pytest.fixture()
def client(app):
    from fastapi.testclient import TestClient

    with TestClient(app) as test_client:
        yield _browser_like(test_client)


# ---------------------------------------------------------------------------
# Phase 1 fixtures: a migrated database and small factories for identity data.
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def alembic_config(database_url: str):
    from alembic.config import Config

    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


@pytest.fixture()
def migrated_engine(tmp_path):
    """A database built by running the real migrations, not create_all()."""
    from alembic import command

    from app.db.engine import build_engine

    database_url = f"sqlite:///{tmp_path / 'app.db'}"
    engine = build_engine(Settings(_env_file=None, database_url=database_url))
    config = alembic_config(database_url)
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    yield engine
    engine.dispose()


@pytest.fixture()
def session(migrated_engine):
    from sqlalchemy.orm import sessionmaker

    factory = sessionmaker(bind=migrated_engine, expire_on_commit=False)
    database_session = factory()
    try:
        yield database_session
    finally:
        database_session.rollback()
        database_session.close()


@pytest.fixture()
def make_org(session):
    from app.modules.identity.models import Organization

    def _make(slug: str = "acme", name: str = "Acme Industries", status: str = "active"):
        organization = Organization(name=name, slug=slug, status=status)
        session.add(organization)
        session.flush()
        return organization

    return _make


@pytest.fixture()
def make_user(session):
    from app.modules.identity.models import User
    from app.modules.identity.security import hash_password

    def _make(
        email: str = "owner@acme.test",
        full_name: str = "Organisation Owner",
        password: str = "correct horse battery",
    ):
        user = User(
            email=email.lower(),
            full_name=full_name,
            password_hash=hash_password(password),
        )
        session.add(user)
        session.flush()
        return user

    return _make


@pytest.fixture()
def seeded(session):
    from app.modules.identity.seed import seed_reference_data

    seed_reference_data(session)
    return session


@pytest.fixture()
def make_membership(session):
    from sqlalchemy import select

    from app.modules.identity.models import Membership, Role

    def _make(organization, user, role_slug: str = "owner", status: str = "active"):
        role = session.scalar(
            select(Role).where(Role.organization_id.is_(None), Role.slug == role_slug)
        )
        assert role is not None, f"system role {role_slug} is not seeded"
        membership = Membership(
            organization_id=organization.id,
            user_id=user.id,
            role_id=role.id,
            status=status,
        )
        session.add(membership)
        session.flush()
        return membership

    return _make


@pytest.fixture()
def api_client(migrated_engine, settings):
    """A TestClient whose database is the migrated one, not the dev file."""
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker

    from app.main import create_app

    application = create_app(settings)
    application.state.engine = migrated_engine
    application.state.session_factory = sessionmaker(
        bind=migrated_engine, expire_on_commit=False
    )
    with TestClient(application) as client:
        yield _browser_like(client)
