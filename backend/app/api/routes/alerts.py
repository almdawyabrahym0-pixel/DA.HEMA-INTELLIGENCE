"""Alerts raised from KPI levels."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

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


@router.get("/events", summary="Alerts raised in this organisation", response_model=list[AlertBody])
def list_all(
    state: str | None = Query(default=None, description="open or acknowledged"),
    principal: Principal = Depends(require_permission("analytics.read")),
    session: Session = Depends(get_db),
) -> list[AlertBody]:
    return [_body(event) for event in list_events(session, principal, state=state)]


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
