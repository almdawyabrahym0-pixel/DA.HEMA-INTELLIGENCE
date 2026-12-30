"""Decision records: propose a recommendation, then approve or reject it once."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_, delete as sql_delete, or_, select
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit
from app.modules.decisions.models import (
    APPROVED,
    COMPLETED,
    EXPIRED,
    IN_PROGRESS,
    PROPOSED,
    REJECTED,
    Decision,
    DecisionRevision,
)
from app.modules.identity.access import Principal, enforce_permission


# How long a proposal waits for a person before it is closed as expired.
DEFAULT_REVIEW_DAYS = 14


def _now() -> datetime:
    return datetime.now(timezone.utc)


class DecisionError(ValueError):
    """The decision cannot be created or moved to the requested state."""


class DecisionNotFoundError(LookupError):
    """No such decision in the caller's organisation."""


def propose(
    session: Session,
    principal: Principal,
    *,
    kind: str,
    title: str,
    summary: str,
    payload: dict[str, Any],
    dataset_id: uuid.UUID | None = None,
    expires_in_days: int | None = DEFAULT_REVIEW_DAYS,
) -> Decision:
    enforce_permission(session, principal, "optimization.run", entity_type="decision")
    decision = Decision(
        organization_id=principal.organization_id,
        dataset_id=dataset_id,
        kind=kind[:40],
        title=title.strip()[:200],
        summary=summary.strip(),
        payload=payload,
        status=PROPOSED,
        proposed_by_user_id=principal.user_id,
        expires_at=(
            _now() + timedelta(days=expires_in_days) if expires_in_days else None
        ),
    )
    session.add(decision)
    session.flush()
    record_audit(
        session,
        action="decision.proposed",
        entity_type="decision",
        entity_id=decision.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"kind": decision.kind, "title": decision.title},
    )
    session.commit()
    from app.modules.notifications.service import notify_decision_waiting

    notify_decision_waiting(session, principal, decision)
    from app.modules.webhooks.service import dispatch

    dispatch(
        session,
        principal.organization_id,
        "decision.proposed",
        {"id": str(decision.id), "title": decision.title, "kind": decision.kind},
    )
    return decision


def list_decisions(
    session: Session,
    principal: Principal,
    *,
    status: str | None = None,
    limit: int = 50,
    cursor: tuple[datetime, uuid.UUID] | None = None,
) -> list[Decision]:
    enforce_permission(session, principal, "decision.read", entity_type="decision")
    # Anything past its review window is closed before the list is read, so the
    # page never shows a proposal that can no longer be approved.
    expire_stale(session, principal)
    query = select(Decision).where(Decision.organization_id == principal.organization_id)
    if status:
        query = query.where(Decision.status == status)
    if cursor is not None:
        seen_at, seen_id = cursor
        query = query.where(
            or_(
                Decision.created_at < seen_at,
                and_(Decision.created_at == seen_at, Decision.id < seen_id),
            )
        )
    return list(
        session.scalars(
            query.order_by(Decision.created_at.desc(), Decision.id.desc()).limit(limit)
        )
    )


def expire_stale(
    session: Session, principal: Principal, *, now: datetime | None = None
) -> list[uuid.UUID]:
    """Close proposals whose review window has passed. Returns what closed.

    Scoped to the caller's organisation: a sweep in one workspace cannot touch
    another's records. A proposal that was already approved, rejected, started
    or completed is left exactly as it is.
    """

    moment = now or _now()
    rows = session.scalars(
        select(Decision).where(
            Decision.organization_id == principal.organization_id,
            Decision.status == PROPOSED,
            Decision.expires_at.is_not(None),
            Decision.expires_at <= moment,
        )
    ).all()
    closed: list[uuid.UUID] = []
    for decision in rows:
        decision.status = EXPIRED
        decision.expired_at = moment
        closed.append(decision.id)
        record_audit(
            session,
            action="decision.expired",
            entity_type="decision",
            entity_id=decision.id,
            organization_id=decision.organization_id,
            actor_user_id=principal.user_id,
            payload={"expires_at": decision.expires_at.isoformat() if decision.expires_at else None},
        )
    if closed:
        session.flush()
    return closed


def get_decision(session: Session, principal: Principal, decision_id: uuid.UUID) -> Decision:
    enforce_permission(session, principal, "decision.read", entity_type="decision")
    decision = session.scalar(
        select(Decision).where(
            Decision.id == decision_id,
            Decision.organization_id == principal.organization_id,
        )
    )
    if decision is None:
        raise DecisionNotFoundError("Decision not found.")
    return decision


def decide(
    session: Session,
    principal: Principal,
    decision_id: uuid.UUID,
    *,
    approve: bool,
    note: str | None = None,
) -> Decision:
    """Approve or reject a proposal. A decision can only be made once."""

    enforce_permission(session, principal, "decision.approve", entity_type="decision")
    expire_stale(session, principal)
    current = get_decision(session, principal, decision_id)
    if current.status == EXPIRED:
        raise DecisionError(
            "This proposal passed its review window and was closed as expired. "
            "Propose it again with current numbers."
        )
    decision = get_decision(session, principal, decision_id)
    if decision.status != PROPOSED:
        raise DecisionError(
            "This decision is already " + decision.status + "; it cannot be decided again."
        )
    decision.status = APPROVED if approve else REJECTED
    decision.decided_by_user_id = principal.user_id
    decision.decided_at = datetime.now(timezone.utc)
    decision.decision_note = (note or "").strip()[:2000] or None
    record_audit(
        session,
        action="decision.approved" if approve else "decision.rejected",
        entity_type="decision",
        entity_id=decision.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"title": decision.title, "note": decision.decision_note},
    )
    if approve and decision.kind == "data_correction":
        # An approved correction is applied here, in the same transaction that
        # records the approval: an approval that cannot be applied is not saved.
        from app.modules.data.corrections import apply_approved

        apply_approved(session, principal, decision)
    session.commit()
    from app.modules.webhooks.service import dispatch

    dispatch(
        session,
        principal.organization_id,
        "decision.approved" if approve else "decision.rejected",
        {"id": str(decision.id), "title": decision.title, "status": decision.status},
    )
    return decision


def assign(
    session: Session,
    principal: Principal,
    decision_id: uuid.UUID,
    *,
    name: str | None = None,
    user_id: uuid.UUID | None = None,
) -> Decision:
    """Name the person accountable for carrying a decision out."""

    enforce_permission(session, principal, "decision.approve", entity_type="decision")
    decision = get_decision(session, principal, decision_id)
    if decision.status in (REJECTED, COMPLETED):
        raise DecisionError(
            "A decision that is " + decision.status + " cannot be assigned."
        )
    if not (name or user_id):
        raise DecisionError("Say who the decision is assigned to.")
    decision.assigned_to_name = (name or "").strip()[:120] or None
    decision.assigned_to_user_id = user_id
    record_audit(
        session,
        action="decision.assigned",
        entity_type="decision",
        entity_id=decision.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"assigned_to": decision.assigned_to_name, "title": decision.title},
    )
    session.commit()
    return decision


def start(session: Session, principal: Principal, decision_id: uuid.UUID) -> Decision:
    """Move an approved decision into execution."""

    enforce_permission(session, principal, "decision.approve", entity_type="decision")
    decision = get_decision(session, principal, decision_id)
    if decision.status != APPROVED:
        raise DecisionError(
            "Only an approved decision can be started; this one is " + decision.status + "."
        )
    decision.status = IN_PROGRESS
    decision.started_at = datetime.now(timezone.utc)
    record_audit(
        session,
        action="decision.started",
        entity_type="decision",
        entity_id=decision.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"title": decision.title},
    )
    session.commit()
    return decision


def complete(
    session: Session,
    principal: Principal,
    decision_id: uuid.UUID,
    *,
    outcome_value: float | None = None,
    outcome_note: str | None = None,
) -> Decision:
    """Close a decision with what actually happened, measured or stated."""

    enforce_permission(session, principal, "decision.approve", entity_type="decision")
    decision = get_decision(session, principal, decision_id)
    if decision.status not in (APPROVED, IN_PROGRESS):
        raise DecisionError(
            "Only an approved or in-progress decision can be completed; this one is "
            + decision.status
            + "."
        )
    if outcome_value is None and not (outcome_note or "").strip():
        raise DecisionError(
            "A completed decision needs an outcome: the measured result, or a note saying what happened."
        )
    decision.status = COMPLETED
    decision.completed_at = datetime.now(timezone.utc)
    decision.outcome_value = outcome_value
    decision.outcome_note = (outcome_note or "").strip()[:2000] or None
    record_audit(
        session,
        action="decision.completed",
        entity_type="decision",
        entity_id=decision.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"title": decision.title, "outcome_value": outcome_value},
    )
    session.commit()
    return decision


def revise(
    session: Session,
    principal: Principal,
    decision_id: uuid.UUID,
    *,
    title: str | None = None,
    summary: str | None = None,
    payload: dict[str, Any] | None = None,
    note: str | None = None,
) -> Decision:
    """Change a proposal, recording what it was before the change.

    Only a proposal can be revised. Once a person has approved it, changing the
    numbers underneath them would make the approval mean something nobody
    agreed to; the way to change an approved decision is a new one.
    """

    enforce_permission(session, principal, "optimization.run", entity_type="decision")
    decision = get_decision(session, principal, decision_id)
    if decision.status != PROPOSED:
        raise DecisionError(
            "Only a proposed decision can be revised; this one is "
            + decision.status
            + ". Propose a new one instead."
        )
    before = {
        "title": decision.title,
        "summary": decision.summary,
        "payload": decision.payload,
    }
    if title is not None:
        decision.title = title.strip()[:200]
    if summary is not None:
        decision.summary = summary.strip()
    if payload is not None:
        decision.payload = payload
    after = {
        "title": decision.title,
        "summary": decision.summary,
        "payload": decision.payload,
    }
    if before == after:
        raise DecisionError("Nothing changed, so there is nothing to record.")

    decision.revision_count += 1
    from app.modules.decisions.models import DecisionRevision

    session.add(
        DecisionRevision(
            decision_id=decision.id,
            revision=decision.revision_count,
            before=before,
            after=after,
            note=(note or "").strip()[:2000] or None,
            changed_by_user_id=principal.user_id,
        )
    )
    record_audit(
        session,
        action="decision.revised",
        entity_type="decision",
        entity_id=decision.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"revision": decision.revision_count, "title": decision.title},
    )
    session.commit()
    return decision


def revisions(session: Session, principal: Principal, decision_id: uuid.UUID) -> list[Any]:
    from sqlalchemy import delete as sql_delete, select

    from app.modules.decisions.models import DecisionRevision

    decision = get_decision(session, principal, decision_id)
    return list(
        session.scalars(
            select(DecisionRevision)
            .where(DecisionRevision.decision_id == decision.id)
            .order_by(DecisionRevision.revision.desc())
        )
    )

def delete_decision(session: Session, principal: Principal, decision_id: uuid.UUID) -> None:
    """Remove one decision record, and say who removed it.

    A decision record is a record, so deleting one is deliberate: it needs the
    approval permission, it takes its revisions with it, and the audit entry
    keeps the title and the status that went away so the log still says what
    was removed (review: an orphan proposal left behind by a deleted dataset
    could not be cleared from the app).
    """

    enforce_permission(session, principal, "decision.approve", entity_type="decision")
    decision = get_decision(session, principal, decision_id)
    title, status = decision.title, decision.status
    session.execute(
        sql_delete(DecisionRevision).where(DecisionRevision.decision_id == decision.id)
    )
    session.delete(decision)
    record_audit(
        session,
        action="decision.deleted",
        entity_type="decision",
        entity_id=decision_id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"title": title, "status": status},
    )
    session.commit()
