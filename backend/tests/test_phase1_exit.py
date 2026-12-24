"""Phase 1 exit test.

Two organisations, four roles, and proof that no role sees what it should not.
"""

from __future__ import annotations

import pytest

from app.modules.audit.service import audit_trail
from app.modules.identity.access import PermissionDeniedError, enforce_permission
from app.modules.identity.auth import (
    InvalidSessionError,
    add_member,
    create_organization,
    create_user,
    login_user,
    logout,
    resolve_principal,
)
from app.modules.identity.models import Branch, Membership
from app.modules.identity.tenancy import TenantContext


@pytest.fixture()
def two_organisations(session, seeded):
    acme_owner = create_user(
        session, email="owner@acme.test", full_name="Acme Owner", password="correct horse battery"
    )
    acme = create_organization(session, name="Acme Industries", slug="acme", owner=acme_owner)

    for role_slug in ("executive", "analyst", "viewer"):
        user = create_user(
            session,
            email=f"{role_slug}@acme.test",
            full_name=role_slug.title(),
            password="correct horse battery",
        )
        add_member(
            session, organization=acme, user=user, role_slug=role_slug, actor_user_id=acme_owner.id
        )

    globex_owner = create_user(
        session, email="owner@globex.test", full_name="Globex Owner", password="correct horse battery"
    )
    globex = create_organization(session, name="Globex", slug="globex", owner=globex_owner)

    session.add_all(
        [
            Branch(organization_id=acme.id, name="Acme Cairo", code="CAI"),
            Branch(organization_id=globex.id, name="Globex Cairo", code="CAI"),
        ]
    )
    session.flush()
    return acme, globex, acme_owner


def _login(session, email):
    return login_user(session, email=email, password="correct horse battery")


def test_each_role_gets_its_own_permission_set(session, two_organisations):
    expectations = {
        "owner@acme.test": {"decision.approve", "user.manage", "inventory.write"},
        "executive@acme.test": {"decision.approve", "audit.read"},
        "analyst@acme.test": {"forecast.run", "optimization.run"},
        "viewer@acme.test": {"analytics.read"},
    }
    for email, expected in expectations.items():
        _, principal, _ = _login(session, email)
        assert expected <= principal.permissions, email

    _, viewer, _ = _login(session, "viewer@acme.test")
    assert "inventory.write" not in viewer.permissions
    assert "decision.approve" not in viewer.permissions


def test_a_refused_action_is_recorded_in_the_audit_trail(session, two_organisations):
    acme, _, _ = two_organisations
    _, viewer, _ = _login(session, "viewer@acme.test")

    with pytest.raises(PermissionDeniedError):
        enforce_permission(session, viewer, "inventory.write")

    trail = audit_trail(session, organization_id=acme.id, limit=200)
    denied = [entry for entry in trail if entry.action == "access.denied"]
    assert denied
    assert denied[0].payload == {"permission": "inventory.write", "role": "viewer"}


def test_one_organisation_cannot_read_another(session, two_organisations):
    acme, globex, _ = two_organisations

    _, globex_principal, _ = _login(session, "owner@globex.test")
    assert globex_principal.organization_id == globex.id

    visible = TenantContext(globex_principal.organization_id).list(session, Branch)
    assert {branch.name for branch in visible} == {"Globex Cairo"}

    acme_entries = audit_trail(session, organization_id=acme.id, limit=200)
    globex_entries = audit_trail(session, organization_id=globex.id, limit=200)

    assert [e.action for e in acme_entries].count("membership.created") == 4
    assert [e.action for e in globex_entries].count("membership.created") == 1

    # No record of one tenant may name a member of the other.
    globex_payloads = " ".join(str(entry.payload) for entry in globex_entries)
    for email in ("owner@acme.test", "analyst@acme.test", "viewer@acme.test"):
        assert email not in globex_payloads


def test_memberships_are_scoped_to_their_organisation(session, two_organisations):
    acme, globex, _ = two_organisations

    acme_memberships = TenantContext(acme.id).list(session, Membership)
    globex_memberships = TenantContext(globex.id).list(session, Membership)

    assert {m.user.email for m in acme_memberships} == {
        "owner@acme.test",
        "executive@acme.test",
        "analyst@acme.test",
        "viewer@acme.test",
    }
    assert {m.user.email for m in globex_memberships} == {"owner@globex.test"}


def test_logout_ends_only_that_session(session, two_organisations):
    first, _, _ = _login(session, "owner@acme.test")
    second, _, _ = _login(session, "owner@acme.test")

    assert logout(session, first) is True
    with pytest.raises(InvalidSessionError):
        resolve_principal(session, first)
    assert resolve_principal(session, second).email == "owner@acme.test"


def test_the_scenario_leaves_a_complete_audit_trail(session, two_organisations):
    acme, _, _ = two_organisations
    _login(session, "analyst@acme.test")

    entries = audit_trail(session, organization_id=acme.id, limit=200)
    actions = [entry.action for entry in entries]
    assert "organization.created" in actions
    assert actions.count("membership.created") == 4
    assert "auth.login" in actions
    assert all(entry.entity_type for entry in entries)
