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


def test_the_brevo_transport_posts_the_message_over_https(monkeypatch):
    captured = {}

    class FakeResponse:
        status = 201

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(request, timeout=None):
        captured["url"] = request.full_url
        captured["headers"] = {key.lower(): value for key, value in request.header_items()}
        captured["body"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    settings = Settings(
        email_provider="brevo",
        brevo_api_key="test-key-not-real",
        brevo_from="DA.HEMA <reports@example.test>",
    )
    message = EmailMessage()
    message["From"] = "reports@example.test"
    message["To"] = "customer@example.test"
    message["Subject"] = "Report: board pack"
    message.set_content("Here it is.")
    message.add_attachment(b"%PDF-1.4 test", maintype="application", subtype="pdf", filename="r.pdf")

    delivery = mail.send(message, settings=settings)

    assert delivery.provider == "brevo"
    assert captured["url"] == mail.BREVO_ENDPOINT
    assert captured["headers"]["api-key"] == "test-key-not-real"
    assert captured["body"]["sender"] == {"email": "reports@example.test", "name": "DA.HEMA"}
    assert captured["body"]["to"] == [{"email": "customer@example.test"}]
    assert captured["body"]["subject"] == "Report: board pack"
    assert captured["body"]["attachment"][0]["name"] == "r.pdf"


def test_without_a_key_brevo_refuses_and_says_what_to_set():
    settings = Settings(email_provider="brevo", brevo_api_key="", brevo_from="")
    assert mail.configured(settings) is False
    with pytest.raises(mail.MailNotConfigured) as failure:
        mail.send(EmailMessage(), settings=settings)
    assert "DAHEMA_BREVO_API_KEY" in str(failure.value)


def test_the_sender_address_follows_the_transport():
    assert mail.sender_address(Settings(smtp_from="local@example.test")) == "local@example.test"
    assert (
        mail.sender_address(
            Settings(email_provider="resend", resend_from="resend@example.test", smtp_from="local@example.test")
        )
        == "resend@example.test"
    )
    assert (
        mail.sender_address(
            Settings(email_provider="brevo", brevo_from="brevo@example.test", smtp_from="local@example.test")
        )
        == "brevo@example.test"
    )


def test_smtp_stays_the_default_so_local_installs_do_not_change():
    assert Settings().email_provider == "smtp"


def test_the_start_command_runs_migrations_before_serving():
    """Every entry point runs the same script, and that script migrates first."""

    script = (REPO / "scripts" / "container_start.sh").read_text(encoding="utf-8")
    procfile = (REPO / "Procfile").read_text(encoding="utf-8")
    deploy = json.loads((REPO / "railway.json").read_text(encoding="utf-8"))
    assert "container_start.sh" in procfile
    assert "container_start.sh" in deploy["deploy"]["startCommand"]
    assert "alembic upgrade head" in script
    assert "uvicorn" in script
    assert "--proxy-headers" in script
    assert "0.0.0.0" in script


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


def test_a_mounted_volume_becomes_the_database_and_uploads_location(tmp_path, monkeypatch):
    """The migration tool and the app must agree on the file, so this is resolved
    when the settings are built, not later at start-up."""

    volume = tmp_path / "data"
    volume.mkdir()
    monkeypatch.delenv("DAHEMA_DATABASE_URL", raising=False)
    monkeypatch.delenv("DAHEMA_UPLOADS_DIR", raising=False)
    settings = Settings(volume_dir=str(volume))
    assert settings.database_url == "sqlite:///" + str((volume / "app.db").resolve())
    assert settings.uploads_dir == str(volume / "uploads")


def test_without_a_volume_it_stays_local(tmp_path, monkeypatch):
    monkeypatch.delenv("DAHEMA_DATABASE_URL", raising=False)
    settings = Settings(volume_dir=str(tmp_path / "no-such-volume"))
    assert settings.database_url.endswith("dahema_dev.db")


def test_runtime_defaults_fill_gaps_and_say_so(tmp_path, monkeypatch, capsys):
    """With nothing configured, start-up picks a database, an uploads folder and a
    secret, and prints which default it took."""

    from app.core import runtime

    monkeypatch.chdir(tmp_path)
    for name in ("DAHEMA_DATABASE_URL", "DAHEMA_UPLOADS_DIR", "DAHEMA_SECRET_KEY", "RAILWAY_PUBLIC_DOMAIN"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(volume_dir=str(tmp_path / "no-volume-here"))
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
    monkeypatch.setenv("DAHEMA_SECRET_KEY", "an-explicit-secret")
    settings = Settings(
        environment="production", cookie_secure=False, volume_dir=str(tmp_path / "no-volume-here")
    )
    prepared = runtime.prepare(settings)
    assert prepared.cookie_secure is True


def test_the_public_domain_from_the_host_becomes_the_base_url(tmp_path, monkeypatch):
    from app.core import runtime

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DAHEMA_SECRET_KEY", "an-explicit-secret")
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "da-hema.up.railway.app")
    prepared = runtime.prepare(
        Settings(public_base_url="", volume_dir=str(tmp_path / "no-volume-here"))
    )
    assert prepared.public_base_url == "https://da-hema.up.railway.app"


def test_the_csrf_token_comes_from_the_session_and_survives_a_new_secret(monkeypatch):
    """BUG-QA-007: the value used to be derived from the deployment's secret key.

    A host that rewrites its secret on every deploy therefore left every open
    session with a CSRF cookie that no longer matched: the pages loaded, reads
    worked, and every write answered 403 until the person signed out and in.
    """

    from app.api.deps import csrf_value_for, expected_csrf_for

    first = csrf_value_for("session-token-abc")
    assert first == expected_csrf_for("session-token-abc")
    assert first != csrf_value_for("another-session")
    assert len(first) == 64

    monkeypatch.setenv("DAHEMA_SECRET_KEY", "a-secret-the-next-deploy-generated")
    get_settings.cache_clear()
    try:
        assert csrf_value_for("session-token-abc") == first
    finally:
        get_settings.cache_clear()


def test_migrations_and_the_app_agree_on_the_volume_database(tmp_path, monkeypatch):
    """The bug this guards against: alembic reading alembic.ini while the app read
    the volume, so a fresh deploy migrated an empty file and every request failed."""

    import subprocess
    import sys

    volume = tmp_path / "volume"
    volume.mkdir()
    env = {
        key: value
        for key, value in __import__("os").environ.items()
        if key not in ("DAHEMA_DATABASE_URL",)
    }
    env["DAHEMA_VOLUME_DIR"] = str(volume)
    env["PYTHONPATH"] = str(REPO / "backend")
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=REPO,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr[-800:]
    assert (volume / "app.db").is_file(), "the migration must land on the volume"

    from app.core.config import Settings

    monkeypatch.setenv("DAHEMA_VOLUME_DIR", str(volume))
    monkeypatch.delenv("DAHEMA_DATABASE_URL", raising=False)
    assert Settings().database_url == "sqlite:///" + str((volume / "app.db").resolve())


def test_the_container_refuses_a_database_without_a_schema(tmp_path):
    from sqlalchemy import create_engine

    from app.core.runtime import assert_schema_present

    empty = create_engine("sqlite:///" + str(tmp_path / "empty.db"))
    settings = Settings(environment="production", volume_dir=str(tmp_path / "none"))
    with pytest.raises(RuntimeError) as failure:
        assert_schema_present(empty, settings)
    message = str(failure.value)
    assert "permissions" in message
    assert "alembic upgrade head" in message


def test_the_start_script_checks_every_step_and_stops_on_failure():
    script = (REPO / "scripts" / "container_start.sh").read_text(encoding="utf-8")
    assert "set -eu" in script
    assert "alembic upgrade head" in script
    assert "FATAL" in script
    assert "schema ok" in script
    assert "--proxy-headers" in script
    assert "exec uvicorn" in script


def test_the_image_and_the_platform_use_the_same_start_script():
    dockerfile = (REPO / "Dockerfile").read_text(encoding="utf-8")
    deploy = json.loads((REPO / "railway.json").read_text(encoding="utf-8"))
    assert "container_start.sh" in dockerfile
    assert deploy["deploy"]["startCommand"].endswith("container_start.sh")
    assert deploy["build"]["builder"] == "DOCKERFILE"


def test_a_hosted_run_is_detected_without_any_variable_set(tmp_path, monkeypatch):
    """The deployed log read environment=local and cookie_secure=False, which is
    wrong on a public https host. The host now identifies itself."""

    from app.core import runtime

    monkeypatch.chdir(tmp_path)
    for name in ("DAHEMA_ENVIRONMENT", "DAHEMA_DATABASE_URL", "DAHEMA_SECRET_KEY", "DAHEMA_COOKIE_SECURE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "da-hema-production.up.railway.app")

    prepared = runtime.prepare(Settings(volume_dir=str(tmp_path / "no-volume")))

    assert prepared.environment == "production"
    assert prepared.cookie_secure is True
    assert prepared.public_base_url == "https://da-hema-production.up.railway.app"


def test_an_explicit_environment_still_wins(tmp_path, monkeypatch):
    from app.core import runtime

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    monkeypatch.setenv("DAHEMA_ENVIRONMENT", "staging")
    monkeypatch.setenv("DAHEMA_SECRET_KEY", "explicit")
    prepared = runtime.prepare(Settings(volume_dir=str(tmp_path / "no-volume")))
    assert prepared.environment == "staging"


def test_without_a_generated_domain_links_stay_relative_and_the_log_says_why(tmp_path, monkeypatch, capsys):
    from app.core import runtime

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("RAILWAY_PUBLIC_DOMAIN", raising=False)
    monkeypatch.setenv("RAILWAY_SERVICE_ID", "srv-123")
    monkeypatch.setenv("DAHEMA_SECRET_KEY", "explicit")
    prepared = runtime.prepare(Settings(volume_dir=str(tmp_path / "no-volume")))
    assert prepared.public_base_url == ""
    assert "generate a domain" in capsys.readouterr().out


def test_security_headers_are_present_on_every_response(api_client):
    response = api_client.get("/health")
    headers = response.headers
    assert "default-src 'self'" in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "same-origin"
    # HSTS only when the request arrived over https
    assert "strict-transport-security" not in headers
    secure = api_client.get("/health", headers={"x-forwarded-proto": "https"})
    assert "max-age" in secure.headers["strict-transport-security"]


def test_readiness_reports_the_schema_revision(api_client):
    body = api_client.get("/health/ready").json()
    assert body["status"] == "ok"
    assert body["components"]["database"]["status"] == "ok"
    assert body["components"]["schema"]["status"] == "ok"
    assert body["tables"] > 0
    assert body["revision"]


def test_the_lock_file_matches_the_pinned_requirements():
    requirements = {}
    for line in (REPO / "requirements.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "==" not in line:
            continue
        name, version = line.split("==", 1)
        # extras such as uvicorn[standard] resolve to the plain package name
        requirements[name.split("[")[0].strip().lower()] = version
    locked = {}
    for line in (REPO / "requirements.lock").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if "==" not in line:
            continue
        name, version = line.split("==", 1)
        locked[name.lower()] = version
    assert requirements, "requirements.txt should pin versions"
    for name, version in requirements.items():
        assert name in locked, name + " is pinned but missing from requirements.lock"
        assert locked[name] == version, name + " differs between requirements.txt and the lock"
