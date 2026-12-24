"""Permissions: who may do what, enforced in the service layer.

The interface is a convenience, never the control. Every check goes through
``Principal.require`` or ``enforce_permission``.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.identity.models import Permission, Role, RolePermission


class PermissionDeniedError(PermissionError):
    """Raised when a principal lacks a permission it needs."""


@dataclass(frozen=True)
class Principal:
    """An authenticated user acting inside one organisation."""

    user_id: uuid.UUID
    email: str
    organization_id: uuid.UUID
    role_slug: str
    permissions: frozenset[str]

    def has(self, code: str) -> bool:
        return code in self.permissions

    def require(self, code: str) -> None:
        if not self.has(code):
            raise PermissionDeniedError(f"missing permission: {code}")


def permissions_for_role(session: Session, role_id: uuid.UUID) -> frozenset[str]:
    statement = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role_id)
    )
    return frozenset(session.scalars(statement))


def principal_for_membership(session: Session, membership) -> Principal:
    role = session.get(Role, membership.role_id)
    if role is None:  # pragma: no cover - foreign key makes this unreachable
        raise PermissionDeniedError("membership has no role")
    return Principal(
        user_id=membership.user_id,
        email=membership.user.email if membership.user is not None else "",
        organization_id=membership.organization_id,
        role_slug=role.slug,
        permissions=permissions_for_role(session, role.id),
    )


def enforce_permission(
    session: Session, principal: Principal, code: str, *, entity_type: str = "permission"
) -> None:
    """Check a permission and record the attempt when it is refused."""
    from app.modules.audit.service import record_audit

    try:
        principal.require(code)
    except PermissionDeniedError:
        record_audit(
            session,
            action="access.denied",
            entity_type=entity_type,
            entity_id=code,
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            payload={"permission": code, "role": principal.role_slug},
        )
        raise
