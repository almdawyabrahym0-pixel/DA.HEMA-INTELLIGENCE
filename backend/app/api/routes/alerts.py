"""Alerts raised from KPI levels."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.pagination import InvalidCursorError, decode_cursor, next_cursor
from app.api.deps import get_db, require_permission
from app.modules.alerts.models import AlertEvent
from app.modules.alerts.service import (
    AlertNotFoundError,
    acknowledge as acknowledge_alert,
    as_dict,
    list_events,
    sweep,
)
from app.modules.identity.access import Principal

router = APIRouter(prefix="/alerts", tags=["alerts"])


class AlertBody(BaseModel):
    id: str
    kpi_id: str | None
    kpi_name: str
    level: str
    observed_value: float | None
    target: float | None
    message: str
    state: str
    acknowledged_at: str | None
    created_at: str


class SweepResult(BaseModel):
    checked: int
    raised: list[dict]
    skipped: list[dict]


def _body(event: AlertEvent) -> AlertBody:
    return AlertBody(**as_dict(event))


@router.post("/sweep", summary="Measure every KPI and raise what is at warning or critical")
def run_sweep(
    principal: Principal = Depends(require_permission("analytics.read")),
    session: Session = Depends(get_db),
) -> SweepResult:
    return SweepResult(**sweep(session, principal))


@router.get(
    "/events",
    summary="Alerts raised in this organisation, newest first, one page at a time",
    response_model=list[AlertBody],
)
def list_all(
    response: Response,
    state: str | None = Query(default=None, description="open or acknowledged"),
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None, description="X-Next-Cursor from the previous page"),
    principal: Principal = Depends(require_permission("analytics.read")),
    session: Session = Depends(get_db),
) -> list[AlertBody]:
    try:
        position = decode_cursor(cursor) if cursor else None
    except InvalidCursorError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    rows = list_events(session, principal, state=state, limit=limit, cursor=position)
    following = next_cursor(rows, limit)
    if following:
        response.headers["X-Next-Cursor"] = following
    return [_body(event) for event in rows]


@router.post("/events/{alert_id}/acknowledge", summary="Acknowledge an alert", response_model=AlertBody)
def acknowledge(
    alert_id: uuid.UUID,
    principal: Principal = Depends(require_permission("analytics.read")),
    session: Session = Depends(get_db),
) -> AlertBody:
    try:
        return _body(acknowledge_alert(session, principal, alert_id))
    except AlertNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
