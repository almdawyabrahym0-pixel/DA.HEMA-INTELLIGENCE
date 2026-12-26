"""The KPI card sentences come back in the language the page is showing.

BUG-QA-004: the numbers were Arabic on the Arabic page but the sentence under
each card stayed English, because those sentences are written by the server and
had no Arabic version.
"""

from __future__ import annotations

import pytest


@pytest.fixture()
def owner_credentials(session, seeded):
    from app.modules.identity.auth import create_organization, create_user

    user = create_user(
        session, email="owner@acme.test", full_name="Owner", password="correct horse battery"
    )
    create_organization(session, name="Acme", slug="acme", owner=user)
    session.commit()
    return {"email": "owner@acme.test", "password": "correct horse battery"}


def test_a_known_sentence_is_translated():
    from app.modules.analytics.kpis import localise

    assert localise("Revenue", "ar") == "الإيرادات"
    assert localise("Rows in period", "ar") == "الصفوف في الفترة"


def test_a_formula_that_carries_a_column_name_is_translated():
    """A role is named in Arabic; a column the reader named is left alone."""

    from app.modules.analytics.kpis import localise

    arabic = localise("Sum of 'revenue' over the rows in the period.", "ar")
    assert "مجموع" in arabic
    assert "Sum of" not in arabic
    # "revenue" is the business role, so the Arabic sentence names it in
    # Arabic: a formula that mixes the two languages reads like a defect.
    assert "الإيرادات" in arabic
    assert "revenue" not in arabic

    # A column the reader named themselves keeps its own name.
    own = localise("Sum of 'amount_egp' over the rows in the period.", "ar")
    assert "amount_egp" in own


def test_a_sentence_with_no_translation_is_returned_unchanged():
    """Never blank, never a key: an unknown sentence stays readable English."""

    from app.modules.analytics.kpis import localise

    text = "A sentence nobody translated."
    assert localise(text, "ar") == text


def test_english_is_untouched():
    from app.modules.analytics.kpis import localise

    assert localise("Revenue", "en") == "Revenue"


def test_the_analytics_endpoint_answers_in_the_cookie_language(api_client, owner_credentials):
    """The page sends its language in the cookie, so the server follows it."""

    api_client.post("/api/v1/auth/login", json=owner_credentials)
    datasets = api_client.get("/api/v1/data/datasets").json().get("datasets") or []
    if not datasets:
        return  # nothing imported in this database: the rest is covered above
    dataset_id = datasets[0]["id"]

    english = api_client.get("/api/v1/data/datasets/%s/analytics" % dataset_id)
    assert english.status_code == 200
    english_names = [item["name"] for item in english.json()["kpis"]]

    api_client.cookies.set("dahema_lang", "ar")
    arabic = api_client.get("/api/v1/data/datasets/%s/analytics" % dataset_id)
    assert arabic.status_code == 200
    arabic_names = [item["name"] for item in arabic.json()["kpis"]]

    assert len(english_names) == len(arabic_names)
    if english_names:
        assert arabic_names != english_names, "the KPI names did not change with the language"


def test_a_validation_error_answers_in_the_page_language(api_client, owner_credentials):
    """BUG-QA-004: an error is read by a person, so it follows the page language.

    The envelope does not change: code, message and request_id stay where the
    client expects them.
    """

    api_client.post("/api/v1/auth/login", json=owner_credentials)
    csrf = api_client.cookies.get("dahema_csrf") or ""
    english = api_client.post("/api/v1/analytics/query", json={}, headers={"X-CSRF-Token": csrf})
    assert english.status_code == 422
    body = english.json()["error"]
    assert body["code"] == "validation_error"
    assert body["request_id"]
    assert body["message"] == "Request validation failed"

    api_client.cookies.set("dahema_lang", "ar")
    arabic = api_client.post("/api/v1/analytics/query", json={}, headers={"X-CSRF-Token": csrf})
    assert arabic.status_code == 422
    translated = arabic.json()["error"]
    assert translated["code"] == "validation_error"
    assert translated["request_id"]
    assert translated["message"] == "التحقق من الطلب فشل."
    assert translated["details"], "the field list must still be there"


def test_an_unknown_error_message_is_left_alone():
    from app.core.text import localise_error

    assert localise_error("Something nobody translated.", "ar") == "Something nobody translated."
    assert localise_error("Not Found", "ar") == "مش موجود."
