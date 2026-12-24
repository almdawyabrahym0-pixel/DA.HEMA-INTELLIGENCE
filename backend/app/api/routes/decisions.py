"""Decision records: propose, list, read, approve and reject."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.modules.data.service import DatasetNotFoundError
from app.modules.decisions.models import Decision
from app.modules.decisions.service import (
    DecisionError,
    DecisionNotFoundError,
    decide,
    get_decision,
    list_decisions,
    propose,
)
from app.modules.identity.access import Principal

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


def _body(decision: Decision) -> DecisionBody:
    return DecisionBody(
        id=str(decision.id),
        kind=decision.kind,
        title=decision.title,
        summary=decision.summary,
        status=decision.status,
        dataset_id=str(decision.dataset_id) if decision.dataset_id else None,
        proposed_by_user_id=str(decision.proposed_by_user_id) if decision.proposed_by_user_id else None,
        decided_by_user_id=str(decision.decided_by_user_id) if decision.decided_by_user_id else None,
        decided_at=decision.decided_at.isoformat() if decision.decided_at else None,
        decision_note=decision.decision_note,
        created_at=decision.created_at.isoformat(),
        payload=decision.payload or {},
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
    status_filter: str | None = Query(default=None, alias="status", pattern="^(proposed|approved|rejected)$"),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(require_permission("decision.read")),
    session: Session = Depends(get_db),
) -> list[DecisionBody]:
    return [_body(item) for item in list_decisions(session, principal, status=status_filter, limit=limit)]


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
