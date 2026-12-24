"""The migrations are the schema. These tests run them for real."""

from __future__ import annotations

import uuid

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.db.engine import build_engine
from app.modules.identity.models import Branch

EXPECTED_TABLES = {
    "organizations",
    "branches",
    "departments",
    "users",
    "roles",
    "permissions",
    "role_permissions",
    "memberships",
    "invitations",
    "sessions",
    "audit_logs",
}


def _config(database_url: str) -> Config:
    from pathlib import Path

    project_root = Path(__file__).resolve().parents[2]
    config = Config(str(project_root / "alembic.ini"))
    config.set_main_option("script_location", str(project_root / "migrations"))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def test_upgrade_creates_every_identity_and_audit_table(migrated_engine):
    tables = set(inspect(migrated_engine).get_table_names())
    assert EXPECTED_TABLES <= tables


def test_upgrade_records_the_head_revision(migrated_engine):
    head = ScriptDirectory.from_config(_config("sqlite://")).get_current_head()
    with migrated_engine.connect() as connection:
        recorded = connection.execute(text("select version_num from alembic_version")).scalar_one()
    assert recorded == head


def test_downgrade_base_removes_the_schema(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'downgrade.db'}"
    engine = build_engine(Settings(_env_file=None, database_url=database_url))
    config = _config(database_url)
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    assert EXPECTED_TABLES <= set(inspect(engine).get_table_names())

    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "base")
    remaining = set(inspect(engine).get_table_names())
    assert not (EXPECTED_TABLES & remaining)
    engine.dispose()


def test_foreign_keys_are_enforced_after_migration(migrated_engine):
    factory = sessionmaker(bind=migrated_engine, expire_on_commit=False)
    with factory() as database_session:
        database_session.add(
            Branch(organization_id=uuid.uuid4(), name="Ghost branch", code="GHOST")
        )
        try:
            database_session.flush()
        except IntegrityError:
            database_session.rollback()
        else:  # pragma: no cover - only runs if the guard is missing
            raise AssertionError("a branch with an unknown organisation was accepted")


def test_audit_logs_have_no_update_column(migrated_engine):
    columns = {column["name"] for column in inspect(migrated_engine).get_columns("audit_logs")}
    assert "updated_at" not in columns
    assert {"action", "entity_type", "entity_id", "payload", "created_at"} <= columns
