"""The public site and the service identity endpoint."""

from __future__ import annotations

import pytest




def test_root_serves_the_site(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    body = response.text
    assert "DA.HEMA Intelligence" in body
    assert "Turn business data into smarter decisions" in body


def test_the_site_links_to_the_login_screen(client):
    body = client.get("/").text
    assert 'href="/login"' in body
    assert "/assets/styles.css" in body


def test_login_page_is_served(client):
    response = client.get("/login")
    assert response.status_code == 200
    assert "login-form" in response.text


def test_app_shell_is_served(client, api_client, session):
    """An internal page is only served to somebody signed in (QA-011)."""

    from conftest import sign_in_for_pages

    sign_in_for_pages(api_client, session)
    response = api_client.get("/app")
    assert response.status_code == 200
    assert "audit-wrap" in response.text

    refused = client.get("/app", follow_redirects=False)
    assert refused.status_code == 303


def test_static_assets_are_served(client):
    css = client.get("/assets/styles.css")
    assert css.status_code == 200
    assert "--navy-900" in css.text
    js = client.get("/assets/app.js")
    assert js.status_code == 200
    assert "DAHEMA_I18N" in client.get("/assets/i18n.js").text


def test_identity_reports_the_product(client, settings):
    body = client.get("/api/v1/identity").json()
    assert body["product"] == "DA.HEMA Intelligence"
    assert body["tagline"] == settings.tagline
    assert body["version"] == settings.version
    assert body["site"] == "/"


def test_identity_advertises_health_docs_and_api(client, settings):
    body = client.get("/api/v1/identity").json()
    assert body["health"] == "/health"
    assert body["docs"] == "/docs"
    assert body["api"] == settings.api_v1_prefix


def test_executive_dashboard_page_is_served(api_client, session):
    from conftest import sign_in_for_pages

    sign_in_for_pages(api_client, session)
    response = api_client.get("/executive")
    assert response.status_code == 200
    assert "Executive dashboard" in response.text
    assert "/assets/executive.js" in response.text


def test_no_public_page_tells_a_visitor_the_modules_are_missing(client):
    """The site used to say, in a picture and in a fallback sentence, that the
    product was a shell whose data would arrive later. A researcher reading the
    landing page reported exactly that. The copy is gone; this keeps it gone."""

    banned = (
        "data modules exist",
        "not built yet",
        "module behind it",
        "area is a shell",
        "does not exist yet",
    )
    for page in ("/", "/guide", "/login", "/signup"):
        body = client.get(page).text.lower()
        for phrase in banned:
            assert phrase not in body, f"{page} still carries the stale claim {phrase!r}"


def test_every_image_on_the_landing_page_is_a_file_that_exists(client):
    """A preview that points at a missing file is a broken first impression."""

    import re
    from pathlib import Path

    markup = client.get("/").text
    assets = Path(__file__).resolve().parents[1] / "app" / "web"
    for src in re.findall(r'src="(/assets/[^"]+)"', markup):
        # A script carries a ?v= so a deploy reaches the browser; the file it
        # names is the part before the query.
        path = src.split("?", 1)[0]
        assert (assets / path.lstrip("/")).exists(), f"the landing page points at a missing file: {src}"
