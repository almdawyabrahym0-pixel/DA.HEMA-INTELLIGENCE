"""Purchase orders prepared from an approved decision."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.modules.decisions.service import DecisionError
from app.modules.execution.orders import OrderNotFoundError, as_dict, confirm, to_eml
from app.modules.identity.access import Principal
from app.core.text import content_disposition

router = APIRouter(prefix="/orders", tags=["orders"])


class OrderBody(BaseModel):
    id: str
    decision_id: str
    supplier_name: str
    supplier_email: str | None
    lines: list[dict]
    total_cost: float
    note: str | None
    status: str
    transport: str | None
    error: str | None
    confirmed_at: str | None
    sent_at: str | None
    created_at: str


class ConfirmResult(BaseModel):
    order: OrderBody
    message: str | None


@router.post("/{order_id}/confirm", summary="Confirm an order and send it if a transport is configured")
def confirm_order(
    order_id: uuid.UUID,
    principal: Principal = Depends(require_permission("procurement.write")),
    session: Session = Depends(get_db),
) -> ConfirmResult:
    try:
        order, note = confirm(session, principal, order_id)
    except OrderNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except DecisionError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    return ConfirmResult(order=OrderBody(**as_dict(order)), message=note)


@router.get("/{order_id}/eml", summary="The order message as a file to send by hand")
def download(
    order_id: uuid.UUID,
    principal: Principal = Depends(require_permission("procurement.write")),
    session: Session = Depends(get_db),
) -> Response:
    try:
        filename, payload = to_eml(session, principal, order_id)
    except OrderNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return Response(
        content=payload,
        media_type="message/rfc822",
        headers={"Content-Disposition": content_disposition(filename)},
    )
