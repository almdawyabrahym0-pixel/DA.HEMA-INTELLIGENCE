"""One test per system role: what it may and may not do."""

from __future__ import annotations

import pytest

from app.modules.identity.access import PermissionDeniedError, Principal
from app.modules.identity.auth import create_organization, create_user, login_user

ROLE_MATRIX = {
    "owner": {
        "allowed": [
            "organization.manage",
            "user.manage",
            "role.manage",
            "audit.read",
            "decision.approve",
            "inventory.write",
        ],
        "denied": [],
    },
    "administrator": {
        "allowed": ["user.manage", "role.manage", "audit.read", "data.import", "decision.approve"],
        "denied": ["organization.manage"],
    },
    "executive": {
        "allowed": ["analytics.read", "audit.read", "decision.approve", "finance.read"],
        "denied": ["user.manage", "inventory.write", "data.import"],
    },
    "manager": {
        "allowed": ["data.import", "forecast.run", "inventory.write", "procurement.write", "production.write"],
        "denied": ["decision.approve", "user.manage", "role.manage"],
    },
    "analyst": {
        "allowed": ["analytics.read", "data.import", "forecast.run", "optimization.run"],
        "denied": ["inventory.write", "decision.approve", "user.manage"],
    },
    "operational_user": {
        "allowed": ["inventory.write", "production.write", "analytics.read"],
        "denied": ["forecast.run", "decision.approve", "audit.read"],
    },
    "viewer": {
        "allowed": ["organization.read", "analytics.read", "finance.read", "decision.read"],
        "denied": ["inventory.write", "decision.approve", "audit.read", "user.manage", "data.import"],
    },
}


@pytest.fixture()
def principal_for(session, seeded):
    def _principal(role_slug: str) -> Principal:
        user = create_user(
            session,
            email=f"{role_slug}@acme.test",
            full_name=role_slug.title(),
            password="correct horse battery",
        )
        organization = create_organization(
            session, name="Acme", slug="acme", owner=user, role_slug=role_slug
        )
        _, principal, _ = login_user(
            session, email=f"{role_slug}@acme.test", password="correct horse battery"
        )
        assert principal.organization_id == organization.id
        return principal

    return _principal


@pytest.mark.parametrize("role_slug", sorted(ROLE_MATRIX))
def test_role_permissions_match_the_matrix(role_slug, principal_for):
    expectations = ROLE_MATRIX[role_slug]
    principal = principal_for(role_slug)

    assert principal.role_slug == role_slug
    for code in expectations["allowed"]:
        assert principal.has(code), f"{role_slug} should hold {code}"
        principal.require(code)  # must not raise
    for code in expectations["denied"]:
        assert not principal.has(code), f"{role_slug} should not hold {code}"
        with pytest.raises(PermissionDeniedError):
            principal.require(code)


def test_viewer_permissions_are_exactly_the_read_only_set(principal_for):
    viewer = principal_for("viewer")
    # audit.read is deliberately excluded: reading the audit trail is an
    # administrative capability, not part of the read-only business set.
    assert viewer.permissions == {
        "organization.read",
        "user.read",
        "analytics.read",
        "finance.read",
        "decision.read",
    }


def test_owner_holds_every_permission(principal_for):
    from app.modules.identity.roles import PERMISSIONS

    assert principal_for("owner").permissions == {p["code"] for p in PERMISSIONS}
