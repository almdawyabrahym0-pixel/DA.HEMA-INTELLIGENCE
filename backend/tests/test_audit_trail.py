"""The audit trail is append-only and tenant-scoped."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.modules.audit.models import AuditLog
from app.modules.audit.service import ImmutableAuditLogError, audit_trail, record_audit


def test_record_audit_writes_a_row_with_an_id(session, make_org):
    organization = make_org()
    entry = record_audit(
        session,
        action="organization.created",
        entity_type="organization",
        entity_id=organization.id,
        organization_id=organization.id,
        payload={"slug": organization.slug},
    )
    assert entry.id is not None
    assert entry.created_at is not None
    assert entry.actor_type == "user"


def test_record_audit_requires_an_action_and_an_entity(session, make_org):
    organization = make_org()
    with pytest.raises(ValueError):
        record_audit(
            session, action="  ", entity_type="organization", organization_id=organization.id
        )
    with pytest.raises(ValueError):
        record_audit(
            session, action="organization.created", entity_type="", organization_id=organization.id
        )


def test_audit_records_cannot_be_updated(session, make_org):
    organization = make_org()
    entry = record_audit(
        session,
        action="user.invited",
        entity_type="user",
        entity_id="someone@acme.test",
        organization_id=organization.id,
    )
    entry.action = "user.deleted"
    with pytest.raises(ImmutableAuditLogError):
        session.flush()
    session.rollback()


def test_audit_records_cannot_be_deleted(session, make_org):
    organization = make_org()
    entry = record_audit(
        session,
        action="user.invited",
        entity_type="user",
        entity_id="someone@acme.test",
        organization_id=organization.id,
    )
    session.delete(entry)
    with pytest.raises(ImmutableAuditLogError):
        session.flush()
    session.rollback()


def test_audit_trail_is_scoped_and_newest_first(session, make_org):
    acme = make_org(slug="acme")
    globex = make_org(slug="globex", name="Globex")
    now = datetime.now(timezone.utc)

    # The append-only guard means created_at must be set at insert time, which
    # is exactly how the service writes it.
    session.add_all(
        [
            AuditLog(
                action="organization.created",
                entity_type="organization",
                organization_id=acme.id,
                created_at=now - timedelta(hours=1),
            ),
            AuditLog(
                action="branch.created",
                entity_type="branch",
                organization_id=acme.id,
                created_at=now,
            ),
            AuditLog(
                action="organization.created",
                entity_type="organization",
                organization_id=globex.id,
                created_at=now,
            ),
        ]
    )
    session.flush()

    trail = audit_trail(session, organization_id=acme.id)
    assert [entry.action for entry in trail] == ["branch.created", "organization.created"]


def test_audit_trail_never_leaks_another_tenant(session, make_org):
    acme = make_org(slug="acme")
    globex = make_org(slug="globex", name="Globex")
    record_audit(session, action="organization.created", entity_type="organization", organization_id=globex.id)

    assert audit_trail(session, organization_id=acme.id) == []


def test_audit_entries_survive_actor_deletion(session, make_org, make_user):
    organization = make_org()
    user = make_user()
    entry = record_audit(
        session,
        action="user.created",
        entity_type="user",
        entity_id=user.id,
        organization_id=organization.id,
        actor_user_id=user.id,
    )
    entry_id = entry.id
    session.delete(user)
    session.flush()
    session.expire_all()

    stored = session.get(AuditLog, entry_id)
    assert stored is not None
    assert stored.actor_user_id is None
    assert stored.action == "user.created"
