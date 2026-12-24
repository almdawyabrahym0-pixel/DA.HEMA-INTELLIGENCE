"""The permission catalogue and the system roles."""

from __future__ import annotations

from sqlalchemy import select

from app.modules.identity.models import Permission, Role, RolePermission
from app.modules.identity.roles import PERMISSIONS, SYSTEM_ROLES
from app.modules.identity.seed import seed_reference_data

READ_ONLY_CODES = {
    "organization.read",
    "user.read",
    "analytics.read",
    "finance.read",
    "decision.read",
}


def _permission_codes_for(session, slug: str) -> set[str]:
    role = session.scalar(select(Role).where(Role.organization_id.is_(None), Role.slug == slug))
    assert role is not None
    statement = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role.id)
    )
    return set(session.scalars(statement))


def test_seed_creates_the_catalogue_and_the_roles(session):
    report = seed_reference_data(session)
    assert report.permissions_created == len(PERMISSIONS)
    assert report.roles_created == len(SYSTEM_ROLES)
    owner = session.scalar(select(Role).where(Role.slug == "owner"))
    assert owner.is_system is True


def test_seed_is_idempotent(session):
    seed_reference_data(session)
    second = seed_reference_data(session)
    assert second.permissions_created == 0
    assert second.roles_created == 0
    assert second.grants_created == 0


def test_viewer_gets_read_only_permissions(session):
    seed_reference_data(session)
    assert _permission_codes_for(session, "viewer") == READ_ONLY_CODES


def test_owner_gets_every_permission(session):
    seed_reference_data(session)
    assert _permission_codes_for(session, "owner") == {p["code"] for p in PERMISSIONS}


def test_executive_can_approve_decisions(session):
    seed_reference_data(session)
    codes = _permission_codes_for(session, "executive")
    assert "decision.approve" in codes
    assert "user.manage" not in codes


def test_administrator_cannot_manage_the_organisation(session):
    seed_reference_data(session)
    codes = _permission_codes_for(session, "administrator")
    assert "organization.manage" not in codes
    assert "user.manage" in codes


def test_analyst_cannot_change_operations(session):
    seed_reference_data(session)
    codes = _permission_codes_for(session, "analyst")
    assert "forecast.run" in codes
    assert "inventory.write" not in codes


def test_every_system_role_has_a_description(session):
    seed_reference_data(session)
    roles = session.scalars(select(Role).where(Role.organization_id.is_(None))).all()
    assert roles
    assert all(role.description for role in roles)
