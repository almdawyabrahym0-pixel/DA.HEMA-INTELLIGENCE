"""Prepare an order from an approved decision, and send it only when told to.

Two separate acts, deliberately. Preparing copies the approved lines into an
order and touches nothing outside this database. Confirming is the act of a
person saying "send this", and even then the message only leaves through a
transport this installation has configured; with no transport configured the
order stays confirmed and its message is available as a file to send by hand.
"""

from __future__ import annotations

import re

import uuid
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.audit.service import record_audit
from app.modules.decisions.models import APPROVED, IN_PROGRESS
from app.modules.decisions.service import DecisionError, get_decision
from app.modules.execution.models import CONFIRMED, FAILED, PREPARED, SENT, PurchaseOrder
from app.modules.identity.access import Principal, enforce_permission
from app.modules.notifications import email as transport


class OrderNotFoundError(LookupError):
    """No such order in the caller's organisation."""


def _lines_from(decision) -> list[dict[str, Any]]:
    payload = decision.payload or {}
    allocation = payload.get("allocation") or []
    lines: list[dict[str, Any]] = []
    for item in allocation:
        quantity = float(item.get("quantity") or 0)
        if quantity <= 0:
            continue
        unit_cost = float(item.get("unit_cost") or 0)
        lines.append(
            {
                "sku": str(item.get("sku") or ""),
                "quantity": quantity,
                "unit_cost": unit_cost,
                "line_total": round(quantity * unit_cost, 2),
            }
        )
    return lines


def get_for_decision(
    session: Session, principal: Principal, decision_id: uuid.UUID
) -> PurchaseOrder | None:
    statement = select(PurchaseOrder).where(
        PurchaseOrder.decision_id == decision_id,
        PurchaseOrder.organization_id == principal.organization_id,
    )
    return session.scalars(statement).first()


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$")


def _checked_email(value: str | None) -> str | None:
    """A supplier address is a delivery destination, so it is checked before it
    is stored: a typo used to be accepted and the order went out to nowhere
    (launch check, item 8)."""
    email = (value or "").strip() or None
    if email and not _EMAIL_RE.match(email):
        raise DecisionError("The supplier email address is not valid. Check it and try again.")
    return email


def prepare(
    session: Session,
    principal: Principal,
    decision_id: uuid.UUID,
    *,
    supplier_name: str,
    supplier_email: str | None = None,
    note: str | None = None,
) -> PurchaseOrder:
    """Copy the approved lines into an order. Nothing is transmitted."""
    enforce_permission(session, principal, "procurement.write", entity_type="purchase_order")
    decision = get_decision(session, principal, decision_id)
    if decision.status not in (APPROVED, IN_PROGRESS):
        raise DecisionError(
            "Only an approved decision can be ordered. This one is " + decision.status + "."
        )
    existing = get_for_decision(session, principal, decision_id)
    if existing is not None:
        return existing
    lines = _lines_from(decision)
    if not lines:
        raise DecisionError("This decision carries no purchase lines to order.")
    order = PurchaseOrder(
        organization_id=principal.organization_id,
        decision_id=decision.id,
        supplier_name=supplier_name.strip()[:200],
        supplier_email=_checked_email(supplier_email),
        lines=lines,
        total_cost=round(sum(line["line_total"] for line in lines), 2),
        note=(note or "").strip() or None,
        status=PREPARED,
        prepared_by_user_id=principal.user_id,
    )
    session.add(order)
    session.flush()
    record_audit(
        session,
        action="order.prepared",
        entity_type="purchase_order",
        entity_id=order.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"decision_id": str(decision.id), "total_cost": order.total_cost, "lines": len(lines)},
    )
    session.commit()
    return order


def _message(order: PurchaseOrder, decision, *, recipient: str) -> EmailMessage:
    settings = get_settings()
    message = EmailMessage()
    message["From"] = (settings.smtp_from or settings.brevo_from or settings.resend_from or "no-reply@localhost").strip()
    message["To"] = recipient
    message["Subject"] = "Purchase order: " + decision.title
    lines = [
        "Purchase order prepared from an approved decision.",
        "",
        "Decision: " + decision.title,
        "Approved: " + (decision.decided_at.strftime("%Y-%m-%d %H:%M") if decision.decided_at else "unknown"),
        "Reference: " + str(order.id),
        "",
        "Lines:",
    ]
    for line in order.lines:
        lines.append(
            "  - %s  %s x %s = %s"
            % (line["sku"], line["quantity"], line["unit_cost"], line["line_total"])
        )
    lines.append("")
    lines.append("Total: " + str(order.total_cost))
    if order.note:
        lines.append("")
        lines.append(order.note)
    message.set_content("\n".join(lines) + "\n")
    return message


def confirm(
    session: Session, principal: Principal, order_id: uuid.UUID
) -> tuple[PurchaseOrder, str | None]:
    """A person says send it. Returns the order and a message for the caller."""
    enforce_permission(session, principal, "procurement.write", entity_type="purchase_order")
    order = session.get(PurchaseOrder, order_id)
    if order is None or order.organization_id != principal.organization_id:
        raise OrderNotFoundError("order not found")
    if order.status in (SENT, FAILED):
        return order, order.error
    if order.status == CONFIRMED:
        return order, "This order is already confirmed; nothing was sent twice."
    decision = get_decision(session, principal, order.decision_id)
    order.status = CONFIRMED
    order.confirmed_by_user_id = principal.user_id
    order.confirmed_at = datetime.now(timezone.utc)
    note: str | None = None
    if not order.supplier_email:
        note = (
            "Confirmed. No supplier address is on this order, so nothing was sent. "
            "Download the message and send it to the supplier yourself."
        )
    elif not transport.configured():
        order.error = transport.not_configured_message()
        note = order.error
    else:
        try:
            delivery = transport.send(_message(order, decision, recipient=order.supplier_email))
        except (transport.MailNotConfigured, transport.MailSendFailed) as error:
            order.status = FAILED
            order.error = str(error)
            note = str(error)
        else:
            order.status = SENT
            order.transport = delivery.provider
            order.sent_at = datetime.now(timezone.utc)
            note = "Sent to " + delivery.recipient + " over " + delivery.provider + "."
    record_audit(
        session,
        action="order." + order.status,
        entity_type="purchase_order",
        entity_id=order.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"decision_id": str(decision.id), "total_cost": order.total_cost},
    )
    session.commit()
    return order, note


def to_eml(
    session: Session, principal: Principal, order_id: uuid.UUID
) -> tuple[str, bytes]:
    order = session.get(PurchaseOrder, order_id)
    if order is None or order.organization_id != principal.organization_id:
        raise OrderNotFoundError("order not found")
    decision = get_decision(session, principal, order.decision_id)
    recipient = order.supplier_email or "supplier@localhost"
    filename = "purchase-order-" + str(order.id)[:8] + ".eml"
    return filename, _message(order, decision, recipient=recipient).as_bytes()


def as_dict(order: PurchaseOrder) -> dict[str, Any]:
    return {
        "id": str(order.id),
        "decision_id": str(order.decision_id),
        "supplier_name": order.supplier_name,
        "supplier_email": order.supplier_email,
        "lines": order.lines,
        "total_cost": order.total_cost,
        "note": order.note,
        "status": order.status,
        "transport": order.transport,
        "error": order.error,
        "confirmed_at": order.confirmed_at.isoformat() if order.confirmed_at else None,
        "sent_at": order.sent_at.isoformat() if order.sent_at else None,
        "created_at": order.created_at.isoformat(),
    }
