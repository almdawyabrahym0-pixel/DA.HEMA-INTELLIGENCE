"""Seed the permission catalogue and the system roles.

Idempotent: running it twice creates nothing new. Safe to call on every start.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.identity.models import Permission, Role, RolePermission
from app.modules.identity.roles import PERMISSIONS, SYSTEM_ROLES


@dataclass
class SeedReport:
    permissions_created: int = 0
    roles_created: int = 0
    grants_created: int = 0
    created_permission_codes: list[str] = field(default_factory=list)
    created_role_slugs: list[str] = field(default_factory=list)


def seed_reference_data(session: Session) -> SeedReport:
    report = SeedReport()

    permissions_by_code: dict[str, Permission] = {}
    for definition in PERMISSIONS:
        permission = session.scalar(
            select(Permission).where(Permission.code == definition["code"])
        )
        if permission is None:
            permission = Permission(
                code=definition["code"],
                module=definition["module"],
                description=definition["description"],
            )
            session.add(permission)
            session.flush()
            report.permissions_created += 1
            report.created_permission_codes.append(permission.code)
        permissions_by_code[permission.code] = permission

    for slug, definition in SYSTEM_ROLES.items():
        role = session.scalar(
            select(Role).where(Role.organization_id.is_(None), Role.slug == slug)
        )
        if role is None:
            role = Role(
                organization_id=None,
                slug=slug,
                name=str(definition["name"]),
                description=str(definition["description"]),
                is_system=True,
            )
            session.add(role)
            session.flush()
            report.roles_created += 1
            report.created_role_slugs.append(slug)

        existing = set(session.scalars(select(RolePermission.permission_id).where(RolePermission.role_id == role.id)))
        for code in definition["permissions"]:  # type: ignore[union-attr]
            permission = permissions_by_code[code]
            if permission.id in existing:
                continue
            session.add(RolePermission(role_id=role.id, permission_id=permission.id))
            report.grants_created += 1

    session.flush()
    return report
