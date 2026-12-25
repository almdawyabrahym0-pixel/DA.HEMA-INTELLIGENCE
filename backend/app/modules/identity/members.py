"""Who is in the organisation, what they may do, and whether they may sign in.

Changing a role or suspending someone takes effect on their next request: the
principal is resolved from the membership on every call, so nothing is cached
to go stale. Two rules protect the organisation from being locked out of
itself: nobody may change their own role or suspend themselves, and the last
active owner cannot be demoted or suspended.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit
from app.modules.identity.access import Principal, enforce_permission
from app.modules.identity.models import Membership, Role, User

ACTIVE = "active"
SUSPENDED = "suspended"


class MemberNotFoundError(LookupError):
    """No such member in the caller's organisation."""


class MemberError(ValueError):
    """The change would break the organisation's ability to administer itself."""


def _membership(session: Session, principal: Principal, user_id: uuid.UUID) -> Membership:
    statement = select(Membership).where(
        Membership.organization_id == principal.organization_id,
        Membership.user_id == user_id,
    )
    membership = session.scalars(statement).first()
    if membership is None:
        raise MemberNotFoundError("member not found")
    return membership


def _role_for(session: Session, principal: Principal, slug: str) -> Role:
    statement = select(Role).where(
        Role.slug == slug,
        (Role.organization_id.is_(None)) | (Role.organization_id == principal.organization_id),
    )
    role = session.scalars(statement).first()
    if role is None:
        raise MemberError("No role with the slug " + slug + ".")
    return role


def _active_owners(session: Session, principal: Principal) -> int:
    statement = (
        select(Membership)
        .join(Role, Role.id == Membership.role_id)
        .where(
            Membership.organization_id == principal.organization_id,
            Membership.status == ACTIVE,
            Role.slug == "owner",
        )
    )
    return len(list(session.scalars(statement)))


def list_members(
    session: Session,
    principal: Principal,
    *,
    limit: int = 50,
    cursor: "tuple[str, uuid.UUID] | None" = None,
) -> list[dict[str, Any]]:
    """Members of the organisation, by name, one page at a time (QA-007)."""

    enforce_permission(session, principal, "user.read", entity_type="membership")
    statement = (
        select(Membership, User, Role)
        .join(User, User.id == Membership.user_id)
        .join(Role, Role.id == Membership.role_id)
        .where(Membership.organization_id == principal.organization_id)
        .order_by(User.full_name, Membership.id)
        .limit(limit)
    )
    if cursor is not None:
        from sqlalchemy import and_, or_

        name, row_id = cursor
        statement = statement.where(
            or_(
                User.full_name > name,
                and_(User.full_name == name, Membership.id > row_id),
            )
        )
    members: list[dict[str, Any]] = []
    for membership, user, role in session.execute(statement):
        members.append(
            {
                "user_id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
                "role_slug": role.slug,
                "role_name": role.name,
                "status": membership.status,
                "is_active": user.is_active,
                "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
                "joined_at": membership.created_at.isoformat(),
                "membership_id": str(membership.id),
            }
        )
    return members


def change_role(
    session: Session, principal: Principal, user_id: uuid.UUID, role_slug: str
) -> dict[str, Any]:
    enforce_permission(session, principal, "user.manage", entity_type="membership")
    if user_id == principal.user_id:
        raise MemberError("You cannot change your own role.")
    membership = _membership(session, principal, user_id)
    role = _role_for(session, principal, role_slug)
    current = session.get(Role, membership.role_id)
    if current is not None and current.slug == role.slug:
        raise MemberError("That member already has the " + role.slug + " role.")
    if current is not None and current.slug == "owner" and _active_owners(session, principal) <= 1:
        raise MemberError("The last active owner cannot be demoted.")
    before = current.slug if current is not None else None
    membership.role_id = role.id
    record_audit(
        session,
        action="member.role_changed",
        entity_type="membership",
        entity_id=membership.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"user_id": str(user_id), "from": before, "to": role.slug},
    )
    session.commit()
    return {"user_id": str(user_id), "role_slug": role.slug, "role_name": role.name}


def set_status(
    session: Session, principal: Principal, user_id: uuid.UUID, status: str
) -> dict[str, Any]:
    enforce_permission(session, principal, "user.manage", entity_type="membership")
    if status not in (ACTIVE, SUSPENDED):
        raise MemberError("Status must be active or suspended.")
    if user_id == principal.user_id:
        raise MemberError("You cannot suspend yourself.")
    membership = _membership(session, principal, user_id)
    role = session.get(Role, membership.role_id)
    if status == SUSPENDED and role is not None and role.slug == "owner":
        if _active_owners(session, principal) <= 1:
            raise MemberError("The last active owner cannot be suspended.")
    before = membership.status
    membership.status = status
    record_audit(
        session,
        action="member.suspended" if status == SUSPENDED else "member.reactivated",
        entity_type="membership",
        entity_id=membership.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"user_id": str(user_id), "from": before, "to": status},
    )
    session.commit()
    return {"user_id": str(user_id), "status": status}
