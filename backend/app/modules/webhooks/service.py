"""Registering receivers and delivering to them, signed so they can trust it.

A delivery is attempted once, recorded either way, and never blocks the action
that caused it: a decision is approved whether or not an endpoint answers. The
body is signed with HMAC-SHA256 over the exact bytes sent, in a header named
``X-DAHEMA-Signature``, so a receiver can prove the message came from here and
was not altered on the way.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import secrets
import socket
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit
from app.modules.identity.access import Principal, enforce_permission
from app.modules.webhooks.models import Webhook, WebhookDelivery

EVENTS = (
    "decision.proposed",
    "decision.approved",
    "decision.completed",
    "order.sent",
    "alert.raised",
)

Sender = Callable[[str, bytes, dict[str, str]], tuple[int | None, str | None]]


class WebhookNotFoundError(LookupError):
    """No such webhook in the caller's organisation."""


class WebhookError(ValueError):
    """The webhook cannot be registered as asked."""


BLOCKED_NAMES = ("localhost", "metadata.google.internal", "metadata", "instance-data")


def _refuse_internal(url: str, *, strict: bool = True) -> None:
    """Refuse an address inside the network this app runs in.

    A webhook URL is supplied by a person, and without this check that person
    could point a delivery at the loopback interface, at a private range, or at
    a cloud metadata address such as 169.254.169.254, and read the answer back
    out of the delivery record. Both the registration and the send are checked,
    because a name can resolve differently the second time.
    """
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if not host:
        raise WebhookError("A webhook URL needs a host.")
    if host in BLOCKED_NAMES or host.endswith(".localhost") or host.endswith(".internal"):
        raise WebhookError(
            "A webhook may not point inside the network this app runs in: " + host
        )
    candidates: list[str] = []
    try:
        candidates.append(str(ipaddress.ip_address(host)))
    except ValueError:
        try:
            for info in socket.getaddrinfo(host, None):
                candidates.append(str(ipaddress.ip_address(info[4][0])))
        except (socket.gaierror, ValueError) as error:
            if strict:
                raise WebhookError("That host could not be resolved: " + host) from error
            # At registration an unresolvable name is not a reason to refuse it:
            # a name that does not resolve here may resolve where the app runs.
            return
    for candidate in candidates:
        address = ipaddress.ip_address(candidate)
        if (
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_reserved
            or address.is_multicast
            or address.is_unspecified
        ):
            raise WebhookError(
                "A webhook may not point inside the network this app runs in: " + host
            )


def _post(url: str, body: bytes, headers: dict[str, str]) -> tuple[int | None, str | None]:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, None
    except urllib.error.HTTPError as error:
        return error.code, "HTTP " + str(error.code)
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return None, str(error)


def register(
    session: Session,
    principal: Principal,
    *,
    url: str,
    events: list[str],
) -> tuple[Webhook, str]:
    enforce_permission(session, principal, "user.manage", entity_type="webhook")
    if not url.startswith(("http://", "https://")):
        raise WebhookError("A webhook URL must start with http:// or https://.")
    _refuse_internal(url, strict=False)
    unknown = [event for event in events if event not in EVENTS]
    if unknown:
        raise WebhookError("Unknown event: " + ", ".join(unknown))
    if not events:
        raise WebhookError("A webhook needs at least one event.")
    secret = secrets.token_urlsafe(32)
    hook = Webhook(
        organization_id=principal.organization_id,
        url=url.strip(),
        secret=secret,
        events=list(events),
        created_by_user_id=principal.user_id,
    )
    session.add(hook)
    session.flush()
    record_audit(
        session,
        action="webhook.registered",
        entity_type="webhook",
        entity_id=hook.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"url": hook.url, "events": list(events)},
    )
    session.commit()
    return hook, secret


def list_hooks(session: Session, principal: Principal) -> list[Webhook]:
    enforce_permission(session, principal, "user.read", entity_type="webhook")
    statement = (
        select(Webhook)
        .where(Webhook.organization_id == principal.organization_id)
        .order_by(Webhook.created_at.desc())
    )
    return list(session.scalars(statement))


def delete_hook(session: Session, principal: Principal, hook_id: uuid.UUID) -> None:
    enforce_permission(session, principal, "user.manage", entity_type="webhook")
    hook = session.get(Webhook, hook_id)
    if hook is None or hook.organization_id != principal.organization_id:
        raise WebhookNotFoundError("webhook not found")
    record_audit(
        session,
        action="webhook.deleted",
        entity_type="webhook",
        entity_id=hook.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"url": hook.url},
    )
    session.delete(hook)
    session.commit()


def deliveries(session: Session, principal: Principal, hook_id: uuid.UUID) -> list[WebhookDelivery]:
    hook = session.get(Webhook, hook_id)
    if hook is None or hook.organization_id != principal.organization_id:
        raise WebhookNotFoundError("webhook not found")
    statement = (
        select(WebhookDelivery)
        .where(WebhookDelivery.webhook_id == hook_id)
        .order_by(WebhookDelivery.created_at.desc())
        .limit(100)
    )
    return list(session.scalars(statement))


def sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def dispatch(
    session: Session,
    organization_id: uuid.UUID,
    event: str,
    payload: dict[str, Any],
    *,
    sender: Sender | None = None,
) -> list[WebhookDelivery]:
    """Send one event to every active receiver that asked for it.

    Never raises because a receiver is down: the failure is recorded on the
    delivery and the action that caused it carries on.
    """
    send = sender or _post
    statement = select(Webhook).where(
        Webhook.organization_id == organization_id, Webhook.is_active.is_(True)
    )
    records: list[WebhookDelivery] = []
    for hook in session.scalars(statement):
        if event not in (hook.events or []):
            continue
        body = json.dumps(
            {"event": event, "sent_at": datetime.now(timezone.utc).isoformat(), "data": payload},
            default=str,
            sort_keys=True,
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "X-DAHEMA-Event": event,
            "X-DAHEMA-Signature": sign(hook.secret, body),
        }
        try:
            if sender is None:
                _refuse_internal(hook.url)
            status_code, error = send(hook.url, body, headers)
        except Exception as failure:  # a receiver must never break the caller
            status_code, error = None, str(failure)
        record = WebhookDelivery(
            webhook_id=hook.id,
            event=event,
            payload=payload,
            status_code=status_code,
            error=error,
            delivered_at=datetime.now(timezone.utc) if status_code and 200 <= status_code < 300 else None,
        )
        session.add(record)
        records.append(record)
    session.commit()
    return records


def as_dict(hook: Webhook) -> dict[str, Any]:
    return {
        "id": str(hook.id),
        "url": hook.url,
        "events": list(hook.events or []),
        "is_active": hook.is_active,
        "created_at": hook.created_at.isoformat(),
    }


def delivery_as_dict(record: WebhookDelivery) -> dict[str, Any]:
    return {
        "id": str(record.id),
        "event": record.event,
        "status_code": record.status_code,
        "error": record.error,
        "delivered_at": record.delivered_at.isoformat() if record.delivered_at else None,
        "created_at": record.created_at.isoformat(),
    }
