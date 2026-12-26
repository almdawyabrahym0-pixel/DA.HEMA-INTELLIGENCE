"""Sending one prepared message, over SMTP or over an HTTPS email API.

Free application hosts commonly block outbound SMTP, so the transport is a
setting rather than an assumption: ``smtp`` for a local install or a host that
allows it, ``resend`` or ``brevo`` for an HTTPS API that works where SMTP is
blocked. The message itself is built once, by the report layer, and handed here
unchanged.
"""

from __future__ import annotations

import base64
import json
import smtplib
import urllib.error
import urllib.request
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import parseaddr

from app.core.config import Settings, get_settings, smtp_configured

RESEND_ENDPOINT = "https://api.resend.com/emails"
BREVO_ENDPOINT = "https://api.brevo.com/v3/smtp/email"


class MailNotConfigured(RuntimeError):
    """No transport on this installation can send mail."""


class MailSendFailed(RuntimeError):
    """The transport refused the message, and says why."""


@dataclass
class Delivery:
    provider: str
    recipient: str


def configured(settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    if settings.email_provider == "resend":
        return bool(settings.resend_api_key.strip() and settings.resend_from.strip())
    if settings.email_provider == "brevo":
        return bool(settings.brevo_api_key.strip() and settings.brevo_from.strip())
    return smtp_configured(settings)


def sender_address(settings: Settings | None = None) -> str:
    """The From address this installation sends with, on whichever transport."""

    settings = settings or get_settings()
    if settings.email_provider == "brevo":
        return (settings.brevo_from or settings.smtp_from or "no-reply@localhost").strip()
    if settings.email_provider == "resend":
        return (settings.resend_from or settings.smtp_from or "no-reply@localhost").strip()
    return (settings.smtp_from or "no-reply@localhost").strip()


def not_configured_message(settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    if settings.email_provider == "brevo":
        return (
            "Sending is not configured on this installation. Set DAHEMA_BREVO_API_KEY and "
            "DAHEMA_BREVO_FROM, or download the .eml file and send it from your own mail client."
        )
    if settings.email_provider == "resend":
        return (
            "Sending is not configured on this installation. Set DAHEMA_RESEND_API_KEY and "
            "DAHEMA_RESEND_FROM, or download the .eml file and send it from your own mail client."
        )
    return (
        "Sending is not configured on this installation. Download the .eml file and send it "
        "from your own mail client, or set the SMTP settings in .env."
    )


def _send_resend(message: EmailMessage, settings: Settings) -> None:
    body = {
        "from": settings.resend_from,
        "to": [message["To"]],
        "subject": message["Subject"],
        "text": message.get_body(preferencelist=("plain",)).get_content(),
    }
    attachments = []
    for part in message.iter_attachments():
        attachments.append(
            {
                "filename": part.get_filename(),
                "content": base64.b64encode(part.get_content()).decode("ascii"),
            }
        )
    if attachments:
        body["attachments"] = attachments
    request = urllib.request.Request(
        RESEND_ENDPOINT,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + settings.resend_api_key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310
            if response.status >= 300:
                raise MailSendFailed("the email API answered " + str(response.status))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:200]
        raise MailSendFailed("the email API refused the message: " + detail) from error
    except urllib.error.URLError as error:
        raise MailSendFailed("the email API could not be reached: " + str(error.reason)) from error


def _send_brevo(message: EmailMessage, settings: Settings) -> None:
    """Post the message to Brevo's transactional endpoint.

    Brevo authenticates with an ``api-key`` header rather than a bearer token,
    and names the sender, the recipients and the attachments differently from
    Resend. The message is the same one the report layer built.
    """

    name, address = parseaddr(settings.brevo_from)
    sender = {"email": (address or settings.brevo_from).strip()}
    if name:
        sender["name"] = name
    body = {
        "sender": sender,
        "to": [{"email": str(message["To"])}],
        "subject": message["Subject"],
        "textContent": message.get_body(preferencelist=("plain",)).get_content(),
        # Brevo sends a freemail sender (a gmail.com address) from its own relay
        # domain so the message passes SPF and DKIM. The reply address is set
        # back to the sender, so a reply reaches a person and not the relay.
        "replyTo": sender,
    }
    attachments = []
    for part in message.iter_attachments():
        attachments.append(
            {
                "name": part.get_filename(),
                "content": base64.b64encode(part.get_content()).decode("ascii"),
            }
        )
    if attachments:
        body["attachment"] = attachments
    request = urllib.request.Request(
        BREVO_ENDPOINT,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "api-key": settings.brevo_api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310
            if response.status >= 300:
                raise MailSendFailed("the email API answered " + str(response.status))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:200]
        raise MailSendFailed("the email API refused the message: " + detail) from error
    except urllib.error.URLError as error:
        raise MailSendFailed("the email API could not be reached: " + str(error.reason)) from error


def smtp_password(settings: Settings) -> str:
    """The password as SMTP expects it, without the spaces it is printed with.

    Google shows an app password as four groups of four, and pasting it that way
    is the natural thing to do. The server wants the sixteen characters, so the
    spaces are removed here rather than in a document nobody reads.
    """

    return "".join((settings.smtp_password or "").split())


def _send_smtp(message: EmailMessage, settings: Settings) -> None:
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as client:
            if settings.smtp_starttls:
                client.starttls()
            if settings.smtp_user:
                client.login(settings.smtp_user, smtp_password(settings))
            client.send_message(message)
    except Exception as error:  # the reason matters more than the class
        raise MailSendFailed("the mail server refused the message: " + str(error)[:200]) from error


def send(message: EmailMessage, *, settings: Settings | None = None) -> Delivery:
    settings = settings or get_settings()
    if not configured(settings):
        raise MailNotConfigured(not_configured_message(settings))
    recipient = str(message["To"])
    if settings.email_provider == "brevo":
        _send_brevo(message, settings)
        return Delivery(provider="brevo", recipient=recipient)
    if settings.email_provider == "resend":
        _send_resend(message, settings)
        return Delivery(provider="resend", recipient=recipient)
    _send_smtp(message, settings)
    return Delivery(provider="smtp", recipient=recipient)
