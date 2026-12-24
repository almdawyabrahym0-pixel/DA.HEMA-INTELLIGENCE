"""What a hosted deployment depends on: settings from the environment, the
cookie flags, the email transport, and the fact that uploads touch no disk."""

from __future__ import annotations

import json
import urllib.request
from email.message import EmailMessage
from pathlib import Path

import pytest

from app.core.config import Settings, get_settings
from app.modules.notifications import email as mail

REPO = Path(__file__).resolve().parents[2]


def test_the_database_url_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("DAHEMA_DATABASE_URL", "sqlite:////tmp/some-other-place.db")
    get_settings.cache_clear()
    try:
        settings = get_settings()
        assert settings.database_url == "sqlite:////tmp/some-other-place.db"
    finally:
        get_settings.cache_clear()


def test_a_postgres_url_is_accepted(monkeypatch):
    monkeypatch.setenv("DAHEMA_DATABASE_URL", "postgresql://user:pass@host:5432/db")
    get_settings.cache_clear()
    try:
        assert get_settings().database_url.startswith("postgresql://")
    finally:
        get_settings.cache_clear()


def test_the_cookie_secure_flag_follows_the_setting(monkeypatch):
    monkeypatch.setenv("DAHEMA_COOKIE_SECURE", "true")
    get_settings.cache_clear()
    try:
        assert get_settings().cookie_secure is True
    finally:
        get_settings.cache_clear()


def test_alembic_reads_the_same_environment_variable(monkeypatch):
    """The migration tool and the app must never point at different databases."""

    source = (REPO / "migrations" / "env.py").read_text(encoding="utf-8")
    assert "DAHEMA_DATABASE_URL" in source
    assert "get_settings().database_url" in source


def test_the_resend_transport_posts_the_message_over_https(monkeypatch):
    captured = {}

    class FakeResponse:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(request, timeout=None):
        captured["url"] = request.full_url
        captured["headers"] = dict(request.header_items())
        captured["body"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    settings = Settings(
        email_provider="resend",
        resend_api_key="test-key-not-real",
        resend_from="reports@example.test",
    )
    message = EmailMessage()
    message["From"] = "reports@example.test"
    message["To"] = "customer@example.test"
    message["Subject"] = "Report: board pack"
    message.set_content("Here it is.")
    message.add_attachment(b"%PDF-1.4 test", maintype="application", subtype="pdf", filename="r.pdf")

    delivery = mail.send(message, settings=settings)

    assert delivery.provider == "resend"
    assert captured["url"] == mail.RESEND_ENDPOINT
    assert captured["headers"]["Authorization"] == "Bearer test-key-not-real"
    assert captured["body"]["to"] == ["customer@example.test"]
    assert captured["body"]["subject"] == "Report: board pack"
    assert captured["body"]["attachments"][0]["filename"] == "r.pdf"


def test_without_a_key_resend_refuses_and_says_what_to_set():
    settings = Settings(email_provider="resend", resend_api_key="", resend_from="")
    assert mail.configured(settings) is False
    with pytest.raises(mail.MailNotConfigured) as failure:
        mail.send(EmailMessage(), settings=settings)
    assert "DAHEMA_RESEND_API_KEY" in str(failure.value)


def test_smtp_stays_the_default_so_local_installs_do_not_change():
    assert Settings().email_provider == "smtp"


def test_the_start_command_runs_migrations_before_serving():
    procfile = (REPO / "Procfile").read_text(encoding="utf-8")
    deploy = json.loads((REPO / "railway.json").read_text(encoding="utf-8"))
    for command in (procfile, deploy["deploy"]["startCommand"]):
        assert "alembic upgrade head" in command
        assert "uvicorn" in command
        assert "--proxy-headers" in command
        assert "0.0.0.0" in command


def test_an_upload_leaves_no_file_on_disk(api_client, tmp_path, monkeypatch, seeded, session):
    """Uploaded bytes are parsed into the database; nothing is written to disk,
    which is why a volume is only needed for the database file itself."""

    from app.modules.identity.auth import create_organization, create_user

    monkeypatch.chdir(tmp_path)
    user = create_user(session, email="disk@data.test", full_name="Disk", password="disk horse battery")
    create_organization(session, name="Disk Co", slug="disk-co", owner=user)
    session.commit()

    login = api_client.post("/api/v1/auth/login", json={"email": "disk@data.test", "password": "disk horse battery"})
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    files = {"file": ("s.csv", b"date,sku,units,revenue\n2026-01-05,A,1,10\n", "text/csv")}
    assert api_client.post("/api/v1/data/datasets", headers=headers, files=files).status_code == 201

    # the database file itself is expected; anything else would be a stray upload
    leftovers = [
        path
        for path in tmp_path.rglob("*")
        if path.is_file() and path.suffix not in (".db", ".sqlite", ".sqlite3", ".db-journal")
    ]
    assert leftovers == [], "an upload should not create files: " + str(leftovers)


def test_the_first_run_setup_page_creates_the_owner(api_client):
    assert api_client.get("/api/v1/setup").json()["needed"] is True
    created = api_client.post(
        "/api/v1/setup",
        json={
            "email": "first@hosted.test",
            "full_name": "First Owner",
            "organization": "Hosted Co",
            "password": "a long enough password",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["organization"] == "Hosted Co"

    assert api_client.get("/api/v1/setup").json()["needed"] is False
    login = api_client.post(
        "/api/v1/auth/login",
        json={"email": "first@hosted.test", "password": "a long enough password"},
    )
    assert login.status_code == 200
    assert login.json()["principal"]["role"] == "owner"


def test_setup_refuses_a_second_account(api_client):
    payload = {
        "email": "second@hosted.test",
        "full_name": "Second",
        "organization": "Hosted Co",
        "password": "a long enough password",
    }
    assert api_client.post("/api/v1/setup", json=payload).status_code == 201
    again = api_client.post("/api/v1/setup", json=payload)
    assert again.status_code == 409


def test_the_setup_page_is_served(api_client):
    response = api_client.get("/setup")
    assert response.status_code == 200
    assert "First setup" in response.text


def test_runtime_defaults_fill_gaps_and_say_so(tmp_path, monkeypatch, capsys):
    """With nothing configured, start-up picks a database, an uploads folder and a
    secret, and prints which default it took."""

    from app.core import runtime

    monkeypatch.chdir(tmp_path)
    for name in ("DAHEMA_DATABASE_URL", "DAHEMA_UPLOADS_DIR", "DAHEMA_SECRET_KEY", "RAILWAY_PUBLIC_DOMAIN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(runtime, "VOLUME", tmp_path / "no-volume-here")

    settings = Settings()
    prepared = runtime.prepare(settings)

    assert prepared.database_url.startswith("sqlite:///")
    assert prepared.uploads_dir.endswith("uploads")
    assert Path(prepared.uploads_dir).is_dir()
    assert prepared.secret_key
    output = capsys.readouterr().out
    assert "database: no DAHEMA_DATABASE_URL" in output
    assert "secret key: generated once and saved" in output
    assert "effective:" in output

    # the secret is persisted, so a restart reuses it instead of changing sessions
    again = runtime.prepare(Settings())
    assert again.secret_key == prepared.secret_key


def test_production_turns_on_the_secure_cookie(tmp_path, monkeypatch):
    from app.core import runtime

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(runtime, "VOLUME", tmp_path / "no-volume-here")
    monkeypatch.setenv("DAHEMA_SECRET_KEY", "an-explicit-secret")
    settings = Settings(environment="production", cookie_secure=False)
    prepared = runtime.prepare(settings)
    assert prepared.cookie_secure is True


def test_the_public_domain_from_the_host_becomes_the_base_url(tmp_path, monkeypatch):
    from app.core import runtime

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(runtime, "VOLUME", tmp_path / "no-volume-here")
    monkeypatch.setenv("DAHEMA_SECRET_KEY", "an-explicit-secret")
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "da-hema.up.railway.app")
    prepared = runtime.prepare(Settings(public_base_url=""))
    assert prepared.public_base_url == "https://da-hema.up.railway.app"


def test_the_csrf_token_is_derived_from_the_secret_when_one_is_set(monkeypatch):
    from app.api.deps import csrf_value_for, expected_csrf_for

    monkeypatch.setenv("DAHEMA_SECRET_KEY", "a-secret-for-this-test-only")
    get_settings.cache_clear()
    try:
        value = csrf_value_for("session-token-abc")
        assert value == expected_csrf_for("session-token-abc")
        assert value != csrf_value_for("another-session")
        assert len(value) == 64
    finally:
        get_settings.cache_clear()
