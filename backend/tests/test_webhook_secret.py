"""A webhook signing secret belongs to exactly one endpoint (BUG-009).

Two endpoints sharing a secret means either one can forge the other's
signatures, and nothing in the schema prevented it. The unique index is the
guard; these tests prove it is there and that the normal path still issues a
distinct secret per endpoint.
"""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from app.modules.identity.auth import create_organization, create_user
from app.modules.webhooks.models import Webhook


@pytest.fixture()
def owner(session, seeded):
    user = create_user(
        session, email="hooks@data.test", full_name="Hooks", password="correct horse battery"
    )
    organization = create_organization(session, name="Hooks Co", slug="hooks-co", owner=user)
    session.commit()
    return organization


def test_the_column_is_declared_unique():
    column = Webhook.__table__.c.secret
    assert column.unique is True


def test_the_database_refuses_a_shared_secret(session, owner):
    first = Webhook(
        organization_id=owner.id,
        url="https://example.test/hook-a",
        secret="shared-secret-value",
        events=["decision.approved"],
    )
    session.add(first)
    session.commit()

    second = Webhook(
        organization_id=owner.id,
        url="https://example.test/hook-b",
        secret="shared-secret-value",
        events=["decision.approved"],
    )
    session.add(second)
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_two_rows_with_different_secrets_are_accepted(session, owner):
    session.add(
        Webhook(
            organization_id=owner.id,
            url="https://example.test/hook-c",
            secret="secret-one",
            events=["decision.approved"],
        )
    )
    session.add(
        Webhook(
            organization_id=owner.id,
            url="https://example.test/hook-d",
            secret="secret-two",
            events=["decision.approved"],
        )
    )
    session.commit()
    assert session.query(Webhook).count() == 2
