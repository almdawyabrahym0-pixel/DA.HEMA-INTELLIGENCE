"""Emailing a report: refused when unconfigured, and actually sent to a local sink."""

from __future__ import annotations

import socketserver
import threading

import pytest

from app.core.config import get_settings
from app.modules.identity.auth import create_organization, create_user

SALES_CSV = (
    "date,sku,units,revenue,cost\n"
    "2026-01-05,A-100,10,500,300\n"
    "2026-02-05,A-100,12,610,360\n"
    "2026-03-05,A-100,14,700,400\n"
    "2026-04-05,A-100,15,760,430\n"
    "2026-05-05,A-100,16,820,470\n"
    "2026-06-05,A-100,17,880,500\n"
)


def _login(api_client, email: str, password: str) -> dict[str, str]:
    response = api_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(session, email="mailer@data.test", full_name="Mailer", password="mailer horse battery")
    create_organization(session, name="Mail Co", slug="mail-co", owner=user)
    session.commit()
    return _login(api_client, "mailer@data.test", "mailer horse battery")


@pytest.fixture()
def report_id(api_client, owner_headers):
    files = {"file": ("sales.csv", SALES_CSV.encode(), "text/csv")}
    dataset = api_client.post(
        "/api/v1/data/datasets", headers=owner_headers, files=files, data={"name": "Mail sales"}
    ).json()
    created = api_client.post(
        "/api/v1/reports",
        headers=owner_headers,
        json={"dataset_id": dataset["id"], "name": "Mail pack"},
    )
    assert created.status_code == 201, created.text
    return created.json()["id"]


@pytest.fixture()
def unconfigured(monkeypatch):
    for name in ("DAHEMA_SMTP_HOST", "DAHEMA_SMTP_FROM", "DAHEMA_SMTP_USER", "DAHEMA_SMTP_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_without_settings_the_send_says_it_is_not_configured(api_client, owner_headers, report_id, unconfigured):
    response = api_client.post(
        f"/api/v1/reports/{report_id}/send", headers=owner_headers, json={"to": "owner@data.test"}
    )
    assert response.status_code == 400
    body = response.text
    assert "smtp_not_configured" in body
    assert "email.eml" in body, "the refusal must point at the fallback"
    assert "not configured" in body.lower()


class _SinkHandler(socketserver.StreamRequestHandler):
    """Speak the part of SMTP that smtplib uses, and keep what arrives.

    The standard library's ``smtpd`` module was removed in Python 3.12 (it sat
    on ``asyncore``, also removed), so the sink is built on ``socketserver``,
    which every supported version still ships.
    """

    def reply(self, line: bytes) -> None:
        self.wfile.write(line)
        self.wfile.flush()

    def handle(self) -> None:
        self.reply(b"220 sink ready\r\n")
        mailfrom = ""
        rcpttos: list[str] = []
        while True:
            raw = self.rfile.readline()
            if not raw:
                return
            command = raw.decode("utf-8", "replace").strip()
            upper = command.upper()
            if upper.startswith("EHLO"):
                self.reply(b"250-sink\r\n250 HELP\r\n")
            elif upper.startswith("HELO"):
                self.reply(b"250 sink\r\n")
            elif upper.startswith("MAIL FROM:"):
                mailfrom = command[len("MAIL FROM:") :].strip().strip("<>")
                self.reply(b"250 OK\r\n")
            elif upper.startswith("RCPT TO:"):
                rcpttos.append(command[len("RCPT TO:") :].strip().strip("<>"))
                self.reply(b"250 OK\r\n")
            elif upper.startswith("DATA"):
                self.reply(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                body = bytearray()
                while True:
                    chunk = self.rfile.readline()
                    if not chunk or chunk in (b".\r\n", b".\n"):
                        break
                    if chunk.startswith(b".."):
                        chunk = chunk[1:]
                    body.extend(chunk)
                self.server.messages.append((mailfrom, list(rcpttos), bytes(body)))
                mailfrom, rcpttos = "", []
                self.reply(b"250 OK: queued\r\n")
            elif upper.startswith("RSET"):
                mailfrom, rcpttos = "", []
                self.reply(b"250 OK\r\n")
            elif upper.startswith("QUIT"):
                self.reply(b"221 Bye\r\n")
                return
            else:
                self.reply(b"250 OK\r\n")


class _Sink(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _SinkHandler)
        self.messages: list[tuple[str, list[str], bytes]] = []


@pytest.fixture()
def smtp_sink(monkeypatch):
    sink = _Sink()
    port = sink.server_address[1]
    thread = threading.Thread(target=sink.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    monkeypatch.setenv("DAHEMA_SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("DAHEMA_SMTP_PORT", str(port))
    monkeypatch.setenv("DAHEMA_SMTP_FROM", "reports@dahema.test")
    monkeypatch.setenv("DAHEMA_SMTP_STARTTLS", "false")
    get_settings.cache_clear()
    yield sink
    sink.shutdown()
    sink.server_close()
    get_settings.cache_clear()


def test_with_settings_the_report_is_actually_sent_to_the_server(api_client, owner_headers, report_id, smtp_sink):
    response = api_client.post(
        f"/api/v1/reports/{report_id}/send",
        headers=owner_headers,
        json={"to": "owner@data.test", "note": "Here is the monthly pack."},
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "sent"

    assert smtp_sink.messages, "the sink received nothing"
    mailfrom, rcpttos, data = smtp_sink.messages[0]
    assert "reports@dahema.test" in mailfrom
    assert "owner@data.test" in rcpttos
    raw = data if isinstance(data, bytes) else data.encode("utf-8", "replace")
    assert b"Mail pack" in raw
    assert b"Here is the monthly pack." in raw
    # the attachment travels base64-encoded, so parse the message and check the part
    from email import policy
    from email.parser import BytesParser

    parsed = BytesParser(policy=policy.default).parsebytes(raw)
    parts = [part for part in parsed.iter_attachments()]
    assert parts and parts[0].get_content_type() == "application/pdf"
    assert parts[0].get_filename().endswith(".pdf")
    assert parts[0].get_content().startswith(b"%PDF-1.4")


def test_a_bad_recipient_is_refused(api_client, owner_headers, report_id, smtp_sink):
    response = api_client.post(
        f"/api/v1/reports/{report_id}/send", headers=owner_headers, json={"to": "nonsense"}
    )
    assert response.status_code in (400, 422)


def test_an_app_password_keeps_working_when_it_is_pasted_in_groups():
    """Google prints an app password as four groups of four, with spaces.

    SMTP wants the sixteen characters, so the spaces are dropped before the
    login rather than being left to fail as an authentication error.
    """

    from app.core.config import Settings
    from app.modules.notifications.email import smtp_password

    settings = Settings(smtp_host="smtp.gmail.com", smtp_from="me@example.test", smtp_password="abcd efgh ijkl mnop")
    assert smtp_password(settings) == "abcdefghijklmnop"
    assert smtp_password(Settings(smtp_host="smtp.gmail.com", smtp_from="me@example.test")) == ""
