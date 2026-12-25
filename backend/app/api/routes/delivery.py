"""Scheduled report delivery: a report, a list of recipients, an interval."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status as http_status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.modules.delivery.service import (
    ScheduleError,
    ScheduleNotFoundError,
    as_dict,
    create,
    delete_schedule,
    delivery_as_dict,
    deliveries,
    get_schedule,
    list_schedules,
    run_schedule,
)
from app.modules.identity.access import Principal

router = APIRouter(prefix="/report-schedules", tags=["report-schedules"])


class ScheduleBody(BaseModel):
    id: str
    report_id: str
    name: str
    recipients: list[str]
    interval_hours: int
    is_active: bool
    next_run_at: str | None
    last_run_at: str | None
    last_status: str | None
    created_at: str


class CreateRequest(BaseModel):
    report_id: uuid.UUID
    name: str = Field(default="", max_length=160)
    recipients: list[str] = Field(min_length=1)
    interval_hours: int = Field(default=24, ge=1, le=720)


class DeliveryBody(BaseModel):
    id: str
    recipients: list[str]
    status: str
    transport: str | None
    error: str | None
    ran_at: str


@router.get("", summary="Schedules in the caller's organisation", response_model=list[ScheduleBody])
def list_all(
    principal: Principal = Depends(require_permission("analytics.read")),
    session: Session = Depends(get_db),
) -> list[ScheduleBody]:
    return [ScheduleBody(**as_dict(schedule)) for schedule in list_schedules(session, principal)]


@router.post("", status_code=http_status.HTTP_201_CREATED, summary="Schedule a report", response_model=ScheduleBody)
def create_schedule(
    payload: CreateRequest,
    principal: Principal = Depends(require_permission("analytics.read")),
    session: Session = Depends(get_db),
) -> ScheduleBody:
    try:
        schedule = create(
            session,
            principal,
            report_id=payload.report_id,
            name=payload.name,
            recipients=payload.recipients,
            interval_hours=payload.interval_hours,
        )
    except ScheduleError as error:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    return ScheduleBody(**as_dict(schedule))


@router.post("/{schedule_id}/run-now", summary="Send it now, without waiting for the interval", response_model=DeliveryBody)
def run_now(
    schedule_id: uuid.UUID,
    principal: Principal = Depends(require_permission("analytics.read")),
    session: Session = Depends(get_db),
) -> DeliveryBody:
    try:
        schedule = get_schedule(session, principal, schedule_id)
        record = run_schedule(session, schedule)
        session.commit()
    except ScheduleNotFoundError as error:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return DeliveryBody(**delivery_as_dict(record))


@router.get("/{schedule_id}/deliveries", summary="Every attempt for one schedule", response_model=list[DeliveryBody])
def list_deliveries(
    schedule_id: uuid.UUID,
    principal: Principal = Depends(require_permission("analytics.read")),
    session: Session = Depends(get_db),
) -> list[DeliveryBody]:
    try:
        return [DeliveryBody(**delivery_as_dict(record)) for record in deliveries(session, principal, schedule_id)]
    except ScheduleNotFoundError as error:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.delete("/{schedule_id}", status_code=http_status.HTTP_204_NO_CONTENT, summary="Remove a schedule")
def remove(
    schedule_id: uuid.UUID,
    principal: Principal = Depends(require_permission("analytics.read")),
    session: Session = Depends(get_db),
) -> None:
    try:
        delete_schedule(session, principal, schedule_id)
    except ScheduleNotFoundError as error:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail=str(error)) from error
