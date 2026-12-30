"""Decision records: propose, list, read, approve and reject."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.pagination import InvalidCursorError, decode_cursor, next_cursor
from app.api.deps import get_db, require_permission
from app.core.text import lang_from, localise_payload
from app.modules.data.service import DatasetNotFoundError
from app.modules.decisions.models import Decision
from app.modules.decisions.service import (
    assign as assign_decision,
    complete as complete_decision,
    revise as revise_decision,
    revisions as decision_revisions,
    start as start_decision,
    DecisionError,
    DecisionNotFoundError,
    decide,
    get_decision,
    list_decisions,
    propose,
)
from app.modules.execution.orders import (
    as_dict as order_as_dict,
    get_for_decision,
    prepare as prepare_order,
)
from app.modules.identity.access import Principal
from app.modules.notifications.service import notify_decision_waiting

router = APIRouter(prefix="/decisions", tags=["decisions"])


class ProposeRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=4000)
    kind: str = Field(default="purchase_plan", max_length=40)
    dataset_id: uuid.UUID | None = None
    payload: dict = Field(default_factory=dict)


class DecideRequest(BaseModel):
    note: str | None = Field(default=None, max_length=2000)


class DecisionBody(BaseModel):
    id: str
    kind: str
    title: str
    summary: str
    status: str
    dataset_id: str | None
    proposed_by_user_id: str | None
    decided_by_user_id: str | None
    decided_at: str | None
    decision_note: str | None
    created_at: str
    payload: dict
    assigned_to_name: str | None = None
    started_at: str | None = None
    completed_at: str | None = None
    outcome_value: float | None = None
    outcome_note: str | None = None
    revision_count: int = 0
    # When the proposal stops being worth deciding. Null means no window was
    # set, which is the case for rows written before this existed.
    expires_at: str | None = None


def _body(decision: Decision) -> DecisionBody:
    return DecisionBody(
        id=str(decision.id),
        kind=decision.kind,
        title=decision.title,
        summary=decision.summary,
        status=decision.status,
        expires_at=decision.expires_at.isoformat() if getattr(decision, "expires_at", None) else None,
        dataset_id=str(decision.dataset_id) if decision.dataset_id else None,
        proposed_by_user_id=str(decision.proposed_by_user_id) if decision.proposed_by_user_id else None,
        decided_by_user_id=str(decision.decided_by_user_id) if decision.decided_by_user_id else None,
        decided_at=decision.decided_at.isoformat() if decision.decided_at else None,
        decision_note=decision.decision_note,
        created_at=decision.created_at.isoformat(),
        payload=decision.payload or {},
        assigned_to_name=decision.assigned_to_name,
        started_at=decision.started_at.isoformat() if decision.started_at else None,
        completed_at=decision.completed_at.isoformat() if decision.completed_at else None,
        outcome_value=decision.outcome_value,
        outcome_note=decision.outcome_note,
        revision_count=decision.revision_count,
    )


@router.post("", status_code=status.HTTP_201_CREATED, summary="Propose a decision", response_model=DecisionBody)
def propose_decision(
    payload: ProposeRequest,
    principal: Principal = Depends(require_permission("optimization.run")),
    session: Session = Depends(get_db),
) -> DecisionBody:
    try:
        decision = propose(
            session,
            principal,
            kind=payload.kind,
            title=payload.title,
            summary=payload.summary,
            payload=payload.payload,
            dataset_id=payload.dataset_id,
        )
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return _body(decision)


@router.get("", summary="Decisions in the caller's organisation", response_model=list[DecisionBody])
def list_all(
    response: Response,
    status_filter: str | None = Query(default=None, alias="status", pattern="^(proposed|approved|rejected|in_progress|completed|expired)$"),
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None, description="X-Next-Cursor from the previous page"),
    principal: Principal = Depends(require_permission("decision.read")),
    session: Session = Depends(get_db),
) -> list[DecisionBody]:
    try:
        position = decode_cursor(cursor) if cursor else None
    except InvalidCursorError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    rows = list_decisions(
        session, principal, status=status_filter, limit=limit, cursor=position
    )
    following = next_cursor(rows, limit)
    if following:
        response.headers["X-Next-Cursor"] = following
    return [_body(item) for item in rows]


@router.get("/{decision_id}", summary="One decision with its evidence", response_model=DecisionBody)
def read_one(
    decision_id: uuid.UUID,
    principal: Principal = Depends(require_permission("decision.read")),
    session: Session = Depends(get_db),
) -> DecisionBody:
    try:
        return _body(get_decision(session, principal, decision_id))
    except DecisionNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.post("/{decision_id}/approve", summary="Approve a proposed decision", response_model=DecisionBody)
def approve(
    decision_id: uuid.UUID,
    payload: DecideRequest,
    principal: Principal = Depends(require_permission("decision.approve")),
    session: Session = Depends(get_db),
) -> DecisionBody:
    try:
        return _body(decide(session, principal, decision_id, approve=True, note=payload.note))
    except DecisionNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except DecisionError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error


@router.post("/{decision_id}/reject", summary="Reject a proposed decision", response_model=DecisionBody)
def reject(
    decision_id: uuid.UUID,
    payload: DecideRequest,
    principal: Principal = Depends(require_permission("decision.approve")),
    session: Session = Depends(get_db),
) -> DecisionBody:
    try:
        return _body(decide(session, principal, decision_id, approve=False, note=payload.note))
    except DecisionNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except DecisionError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error


class AssignBody(BaseModel):
    name: str | None = None
    user_id: uuid.UUID | None = None


class CompleteBody(BaseModel):
    outcome_value: float | None = None
    outcome_note: str | None = None


class ReviseBody(BaseModel):
    title: str | None = None
    summary: str | None = None
    payload: dict | None = None
    note: str | None = None


@router.post("/{decision_id}/assign", summary="Name the person accountable for a decision")
def assign(
    decision_id: uuid.UUID,
    body: AssignBody,
    principal: Principal = Depends(require_permission("decision.approve")),
    session: Session = Depends(get_db),
) -> DecisionBody:
    try:
        decision = assign_decision(
            session, principal, decision_id, name=body.name, user_id=body.user_id
        )
    except DecisionNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except DecisionError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return _body(decision)


@router.post("/{decision_id}/start", summary="Move an approved decision into execution")
def start(
    decision_id: uuid.UUID,
    principal: Principal = Depends(require_permission("decision.approve")),
    session: Session = Depends(get_db),
) -> DecisionBody:
    try:
        decision = start_decision(session, principal, decision_id)
    except DecisionNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except DecisionError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return _body(decision)


@router.post("/{decision_id}/complete", summary="Close a decision with its measured outcome")
def complete(
    decision_id: uuid.UUID,
    body: CompleteBody,
    principal: Principal = Depends(require_permission("decision.approve")),
    session: Session = Depends(get_db),
) -> DecisionBody:
    try:
        decision = complete_decision(
            session,
            principal,
            decision_id,
            outcome_value=body.outcome_value,
            outcome_note=body.outcome_note,
        )
    except DecisionNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except DecisionError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return _body(decision)


@router.post("/{decision_id}/revise", summary="Change a proposal, recording what it was")
def revise(
    decision_id: uuid.UUID,
    body: ReviseBody,
    principal: Principal = Depends(require_permission("optimization.run")),
    session: Session = Depends(get_db),
) -> DecisionBody:
    try:
        decision = revise_decision(
            session,
            principal,
            decision_id,
            title=body.title,
            summary=body.summary,
            payload=body.payload,
            note=body.note,
        )
    except DecisionNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except DecisionError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return _body(decision)


@router.get("/{decision_id}/revisions", summary="Every recorded change to a proposal")
def revisions(
    decision_id: uuid.UUID,
    principal: Principal = Depends(require_permission("optimization.run")),
    session: Session = Depends(get_db),
) -> dict:
    try:
        items = decision_revisions(session, principal, decision_id)
    except DecisionNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return {
        "count": len(items),
        "revisions": [
            {
                "revision": item.revision,
                "before": item.before,
                "after": item.after,
                "note": item.note,
                "changed_at": item.created_at.isoformat() if item.created_at else None,
            }
            for item in items
        ],
    }


class DetectBody(BaseModel):
    dataset_id: uuid.UUID


@router.delete(
    "/{decision_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove one decision record",
)
def delete_decision(
    decision_id: uuid.UUID,
    principal: Principal = Depends(require_permission("decision.approve")),
    session: Session = Depends(get_db),
) -> Response:
    from app.modules.decisions.service import delete_decision as remove

    try:
        remove(session, principal, decision_id)
    except DecisionNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/expire",
    summary="Close the proposals that passed their review window",
)
def expire(
    principal: Principal = Depends(require_permission("decision.read")),
    session: Session = Depends(get_db),
) -> dict:
    """Run the sweep now instead of waiting for the next read of the list.

    A proposal nobody decided inside its window is closed as expired rather
    than left waiting: an approval of last quarter's numbers is not an approval
    of today's decision.
    """

    from app.modules.decisions.service import expire_stale

    closed = expire_stale(session, principal)
    session.commit()
    return {"expired": len(closed), "ids": [str(item) for item in closed]}


@router.post("/detect", summary="Propose decisions from what the data shows, without a person starting it")
def detect(
    body: DetectBody,
    request: Request,
    principal: Principal = Depends(require_permission("optimization.run")),
    session: Session = Depends(get_db),
) -> dict:
    from app.modules.decisions.detect import detect as run_detection

    try:
        result = run_detection(session, principal, body.dataset_id)
    except Exception as error:  # noqa: BLE001 - a missing dataset is a 404, anything else is honest
        from app.modules.data.service import DatasetNotFoundError

        if isinstance(error, DatasetNotFoundError):
            raise HTTPException(status_code=404, detail=str(error)) from error
        raise
    session.commit()
    return localise_payload(result, lang_from(request.cookies))


class PrepareOrderRequest(BaseModel):
    supplier_name: str = Field(min_length=1, max_length=200)
    supplier_email: str | None = Field(default=None, max_length=320)
    note: str | None = Field(default=None, max_length=2000)


class NotifyResult(BaseModel):
    recipients: int
    sent: int
    message: str


@router.post("/{decision_id}/notify", summary="Tell the approvers a decision is waiting", response_model=NotifyResult)
def notify(
    decision_id: uuid.UUID,
    principal: Principal = Depends(require_permission("decision.read")),
    session: Session = Depends(get_db),
) -> NotifyResult:
    try:
        decision = get_decision(session, principal, decision_id)
    except DecisionNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    created = notify_decision_waiting(session, principal, decision)
    sent = sum(1 for item in created if item.status == "sent")
    return NotifyResult(
        recipients=len(created),
        sent=sent,
        message=(
            "Sent to %d of %d approvers." % (sent, len(created))
            if sent
            else "Recorded for %d approvers; no transport is configured, so each message is available as a file." % len(created)
        ),
    )


@router.post("/{decision_id}/order", summary="Prepare a purchase order from an approved decision")
def prepare_purchase_order(
    decision_id: uuid.UUID,
    payload: PrepareOrderRequest,
    principal: Principal = Depends(require_permission("procurement.write")),
    session: Session = Depends(get_db),
):
    try:
        order = prepare_order(
            session,
            principal,
            decision_id,
            supplier_name=payload.supplier_name,
            supplier_email=payload.supplier_email,
            note=payload.note,
        )
    except DecisionNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except DecisionError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    return order_as_dict(order)


@router.get("/{decision_id}/order", summary="The order prepared for a decision, if any")
def read_purchase_order(
    decision_id: uuid.UUID,
    principal: Principal = Depends(require_permission("decision.read")),
    session: Session = Depends(get_db),
):
    order = get_for_decision(session, principal, decision_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="no order for this decision")
    return order_as_dict(order)
