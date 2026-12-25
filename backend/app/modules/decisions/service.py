"""Decision records: propose a recommendation, then approve or reject it once."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit
from app.modules.decisions.models import APPROVED, PROPOSED, REJECTED, Decision
from app.modules.identity.access import Principal, enforce_permission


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
    return decision


def list_decisions(
    session: Session, principal: Principal, *, status: str | None = None, limit: int = 50
) -> list[Decision]:
    enforce_permission(session, principal, "decision.read", entity_type="decision")
    query = select(Decision).where(Decision.organization_id == principal.organization_id)
    if status:
        query = query.where(Decision.status == status)
    return list(session.scalars(query.order_by(Decision.created_at.desc()).limit(limit)))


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
    return decision
