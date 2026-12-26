"""A user's own interface preferences."""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user


@pytest.fixture(autouse=True)
def _signed_in_pages(api_client, session):
    """These tests read pages, and pages now need a session (QA-011)."""

    from conftest import sign_in_for_pages

    sign_in_for_pages(api_client, session)



def _login(api_client, email: str, password: str) -> dict[str, str]:
    response = api_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def user_headers(api_client, session, seeded):
    user = create_user(session, email="prefs@data.test", full_name="Prefs", password="prefs horse battery")
    create_organization(session, name="Prefs Co", slug="prefs-co", owner=user)
    session.commit()
    return _login(api_client, "prefs@data.test", "prefs horse battery")


def test_defaults_are_returned_before_anything_is_saved(api_client, user_headers):
    body = api_client.get("/api/v1/me/preferences", headers=user_headers).json()
    # A new account starts in the operator's own timezone: UTC made every
    # export print two hours behind the page (final review, item 2).
    assert body == {
        "language": "en",
        "timezone": "Africa/Cairo",
        "date_format": "YYYY-MM-DD",
        "currency": "",
    }


def test_saving_then_reading_back(api_client, user_headers):
    saved = api_client.put(
        "/api/v1/me/preferences",
        headers=user_headers,
        json={"language": "ar", "timezone": "Africa/Cairo", "date_format": "DD/MM/YYYY", "currency": "egp"},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["language"] == "ar"
    assert saved.json()["currency"] == "EGP"
    again = api_client.get("/api/v1/me/preferences", headers=user_headers).json()
    assert again["timezone"] == "Africa/Cairo"


def test_a_language_that_does_not_exist_is_refused(api_client, user_headers):
    response = api_client.put(
        "/api/v1/me/preferences", headers=user_headers, json={"language": "fr", "timezone": "UTC"}
    )
    assert response.status_code == 400
    assert "Language must be" in response.text


def test_a_bad_date_format_is_refused(api_client, user_headers):
    response = api_client.put(
        "/api/v1/me/preferences",
        headers=user_headers,
        json={"language": "en", "timezone": "UTC", "date_format": "yesterday"},
    )
    assert response.status_code == 400


def test_preferences_are_per_user(api_client, user_headers, session, seeded):
    api_client.put(
        "/api/v1/me/preferences", headers=user_headers, json={"language": "ar", "timezone": "Africa/Cairo"}
    )
    other = create_user(session, email="prefs2@data.test", full_name="Other", password="other horse battery")
    create_organization(session, name="Other Prefs Co", slug="other-prefs-co", owner=other)
    session.commit()
    other_headers = _login(api_client, "prefs2@data.test", "other horse battery")
    assert api_client.get("/api/v1/me/preferences", headers=other_headers).json()["language"] == "en"


def test_the_settings_page_is_served(api_client):
    response = api_client.get("/settings")
    assert response.status_code == 200
    assert "Settings" in response.text


def test_the_settings_page_offers_every_preference_field(api_client):
    """A field that the page never renders cannot be saved from the interface."""
    body = api_client.get("/settings").text
    for field in ('id="language"', 'id="timezone"', 'id="date_format"', 'id="currency"'):
        assert field in body


def test_the_interface_adopts_the_saved_language(api_client):
    """The saved language must reach the page, otherwise the setting is decoration."""
    script = api_client.get("/assets/app.js").text
    assert "adoptSavedLanguage" in script
    assert "/api/v1/me/preferences" in script
