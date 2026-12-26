"""The sweep's second round: names, ranges, warnings, and the words on screen.

Every test here pins something a person saw wrong on the live site:

* a validation failure that named no field ("Request validation failed") now
  names the field and the range it accepts, in the page's language;
* a file that is not a business table is imported but said out loud, and its
  score cannot read as healthy;
* a file over the row limit is refused with a sentence;
* a ligature in the PDF still copies as both its letters, so the hamza is not
  lost;
* a report's own timestamp is the reader's timezone, not UTC;
* a decision's notification reads in the page's language;
* the language switch is wired on the pages that do not load app.js.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

from app.modules.identity.auth import create_organization, create_user

CSV = (
    b"date,item,units,revenue\n"
    b"2026-01-01,A,3,30\n"
    b"2026-01-02,B,5,50\n"
)

NOT_DATA = b"hello,world\nfoo,bar\nbaz,qux\n"


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(
        session, email="sweep5@data.test", full_name="Sweep Five", password="correct horse battery"
    )
    create_organization(session, name="Sweep Five Co", slug="sweep-five-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "sweep5@data.test", "password": "correct horse battery"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def dataset(api_client, owner_headers):
    response = api_client.post(
        "/api/v1/data/datasets",
        headers=owner_headers,
        files={"file": ("sales.csv", CSV, "text/csv")},
        data={"name": "Sales"},
    )
    assert response.status_code == 201, response.text
    return response.json()


# --- a validation failure names the field and the range ---------------------


def test_a_zero_budget_says_which_field_and_what_it_accepts(api_client, owner_headers, dataset):
    response = api_client.post(
        "/api/v1/optimize",
        headers=owner_headers,
        json={"dataset_id": dataset["id"], "budget": 0, "capacity": 1000, "periods": 1},
    )
    assert response.status_code == 422, response.text
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["message"] == "budget must be more than 0."


def test_the_same_failure_reads_in_arabic_with_the_field_named(
    api_client, owner_headers, dataset
):
    response = api_client.post(
        "/api/v1/optimize",
        headers=owner_headers,
        cookies={"dahema_lang": "ar"},
        json={"dataset_id": dataset["id"], "budget": -5, "capacity": 1000, "periods": 1},
    )
    assert response.status_code == 422, response.text
    assert "الميزانية" in response.json()["error"]["message"]


def test_a_lead_time_beyond_the_range_names_the_lead_time(api_client, owner_headers, dataset):
    response = api_client.post(
        "/api/v1/optimize/reorder",
        headers=owner_headers,
        json={"dataset_id": dataset["id"], "lead_time_periods": 1000, "service_level": 0.95},
    )
    assert response.status_code == 422, response.text
    message = response.json()["error"]["message"]
    assert "lead time" in message
    assert "365" in message


def test_a_zero_interval_on_a_report_schedule_names_the_interval(
    api_client, owner_headers, dataset
):
    created = api_client.post(
        "/api/v1/reports",
        headers=owner_headers,
        json={"dataset_id": dataset["id"], "name": "Board pack"},
    )
    assert created.status_code == 201, created.text
    report_id = created.json()["id"]

    response = api_client.post(
        "/api/v1/report-schedules",
        headers=owner_headers,
        cookies={"dahema_lang": "ar"},
        json={
            "report_id": report_id,
            "name": "Weekly",
            "recipients": ["ops@example.com"],
            "interval_hours": 0,
        },
    )
    assert response.status_code == 422, response.text
    message = response.json()["error"]["message"]
    assert "الفاصل" in message, message
    assert "1" in message


def test_a_bad_recipient_is_refused_in_arabic(api_client, owner_headers, dataset):
    created = api_client.post(
        "/api/v1/reports",
        headers=owner_headers,
        json={"dataset_id": dataset["id"], "name": "Board pack"},
    )
    report_id = created.json()["id"]
    response = api_client.post(
        "/api/v1/report-schedules",
        headers=owner_headers,
        cookies={"dahema_lang": "ar"},
        json={
            "report_id": report_id,
            "name": "Weekly",
            "recipients": ["not-an-email"],
            "interval_hours": 24,
        },
    )
    assert response.status_code == 400, response.text
    assert "بريد" in response.json()["error"]["message"]


def test_a_webhook_url_that_is_not_a_url_is_refused_in_arabic(api_client, owner_headers):
    response = api_client.post(
        "/api/v1/webhooks",
        headers=owner_headers,
        cookies={"dahema_lang": "ar"},
        json={"url": "not-a-url", "events": ["decision.approved"]},
    )
    assert response.status_code == 400, response.text
    assert "http" in response.json()["error"]["message"]


def test_a_source_that_cannot_be_reached_gets_a_sentence_not_a_traceback(
    api_client, owner_headers
):
    """The page showed "(psycopg2.OperationalError) could not translate host name"."""

    created = api_client.post(
        "/api/v1/data/sources",
        headers=owner_headers,
        json={
            "name": "Bad host",
            "kind": "postgresql",
            "host": "db.invalid",
            "port": 5432,
            "database": "qadb",
            "username": "qa",
            "password": "not-a-real-password",
        },
    )
    if created.status_code == 422 and "secret key" in created.text:
        pytest.skip("this deployment has no secret key, so a source password cannot be stored")
    assert created.status_code == 201, created.text
    source_id = created.json()["id"]

    result = api_client.post(
        "/api/v1/data/sources/%s/test" % source_id,
        headers=owner_headers,
        cookies={"dahema_lang": "ar"},
    )
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["ok"] is False
    assert "psycopg2" not in body["message"], body["message"]
    assert "قاعدة البيانات" in body["message"], body["message"]


def test_a_detected_restock_carries_the_line_the_order_copies(api_client, owner_headers):
    """The order button answered "no purchase lines" for every decision the
    product can create, because detection stored no allocation (sweep item 2)."""

    csv = (
        b"date,item,units,unit_cost,revenue,stock\n"
        b"2026-01-05,A,10,5,200,2\n"
        b"2026-01-12,B,4,25,300,1\n"
        b"2026-01-20,C,6,10,100,1\n"
    )
    created = api_client.post(
        "/api/v1/data/datasets",
        headers=owner_headers,
        files={"file": ("stock.csv", csv, "text/csv")},
        data={"name": "Stock"},
    )
    assert created.status_code == 201, created.text
    dataset_id = created.json()["id"]

    detected = api_client.post(
        "/api/v1/decisions/detect", headers=owner_headers, json={"dataset_id": dataset_id}
    )
    assert detected.status_code in (200, 201), detected.text
    listed = api_client.get("/api/v1/decisions", headers=owner_headers).json()
    items = listed if isinstance(listed, list) else listed.get("decisions", [])
    restock = [item for item in items if item.get("kind") == "restock"]
    assert restock, items

    decision = api_client.get(
        "/api/v1/decisions/%s" % restock[0]["id"], headers=owner_headers
    ).json()
    allocation = (decision.get("payload") or {}).get("allocation") or []
    assert allocation, "a restock proposal must carry the line the order copies"
    assert allocation[0]["quantity"] > 0
    assert allocation[0]["unit_cost"] > 0


# --- a file that is not business data ---------------------------------------


def test_a_file_that_is_not_business_data_is_flagged_and_capped(api_client, owner_headers):
    response = api_client.post(
        "/api/v1/data/datasets",
        headers=owner_headers,
        files={"file": ("hello.csv", NOT_DATA, "text/csv")},
        data={"name": "Hello"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    codes = [issue["code"] for issue in body["issues"]]
    assert "not_business_data" in codes, codes
    assert body["quality_score"] <= 40, "a file that is not data must not read as healthy"


def test_a_business_file_is_not_flagged(api_client, owner_headers, dataset):
    codes = [issue["code"] for issue in dataset["issues"]]
    assert "not_business_data" not in codes
    assert dataset["quality_score"] > 40


def test_a_file_over_the_row_limit_is_refused_with_a_sentence(
    api_client, owner_headers, monkeypatch
):
    from app.modules.data import profiling

    monkeypatch.setattr(profiling, "MAX_ROWS", 1)
    response = api_client.post(
        "/api/v1/data/datasets",
        headers=owner_headers,
        cookies={"dahema_lang": "ar"},
        files={"file": ("big.csv", CSV, "text/csv")},
        data={"name": "Big"},
    )
    assert response.status_code == 422, response.text
    message = response.json()["error"]["message"]
    assert "200,000" in message or "صفوف" in message, message


# --- the PDF keeps both letters of a ligature -------------------------------


def test_a_lam_alef_ligature_carries_both_letters_for_copying():
    from app.modules.reports import arabic

    shaped = arabic.shape("الأول")
    ligatures = [(glyph, base) for glyph, base in shaped if glyph == "\ufef7"]
    assert ligatures, "lam + alef must be one glyph"
    assert ligatures[0][1] == "لأ", "the glyph stands for both letters, so copying keeps the hamza"


def test_the_pdf_text_layer_maps_the_ligature_to_two_characters():
    from app.modules.reports.pdf import PdfDocument

    document = PdfDocument()
    document.text("الأول", size=14)
    payload = document.to_bytes(title="t")
    assert b"<02C3>" in payload or document.glyphs, document.glyphs
    ligature = [glyph for glyph, base in document.glyphs.items() if base == "لأ"]
    assert ligature, "the ligature must be recorded with both letters"


# --- a report's own timestamp is the reader's timezone ----------------------


def test_a_report_stamp_is_local_not_utc(session, owner_headers):
    from app.modules.identity import preferences as preference_service
    from app.modules.identity.access import Principal
    from app.modules.reports import service as report_service

    principal = Principal(
        user_id=uuid.uuid4(),
        organization_id=uuid.uuid4(),
        email="nobody@example.com",
        role_slug="owner",
        permissions=frozenset(),
    )
    # The helper reads the saved timezone; with no row it must not crash.
    stamp = report_service._local_stamp(session, principal, datetime(2026, 12, 26, 15, 22))
    assert stamp.startswith("2026-12-26")


def test_a_saved_cairo_timezone_moves_the_stamp_forward(session, owner_headers):
    from sqlalchemy import select

    from app.modules.identity.models import User, UserPreference
    from app.modules.identity.access import Principal
    from app.modules.reports import service as report_service

    user = session.scalars(select(User).where(User.email == "sweep5@data.test")).one()
    organization_id = user.memberships[0].organization_id if user.memberships else None
    if organization_id is None:
        pytest.skip("membership shape differs in this build")
    session.add(
        UserPreference(user_id=user.id, language="en", timezone="Africa/Cairo", date_format="DD/MM/YYYY", currency="")
    )
    session.commit()
    principal = Principal(
        user_id=user.id,
        organization_id=organization_id,
        email="sweep5@data.test",
        role_slug="owner",
        permissions=frozenset(),
    )
    stamp = report_service._local_stamp(session, principal, datetime(2026, 12, 26, 15, 22))
    assert stamp == "2026-12-26 17:22", stamp


# --- a notification reads in the page's language ----------------------------


def test_a_decision_notification_is_translated_line_by_line():
    from app.core.text import localise_notification

    subject = localise_notification(
        "A decision is waiting for your approval: Buy more A", "ar"
    )
    assert subject.startswith("فيه قرار مستني موافقتك:")
    assert "Buy more A" in subject, "the decision's own title is not translated"

    body = localise_notification(
        "Buy more A\n\nReorder A before the week ends.\n\nKind: purchase\nProposed: 2026-12-26 15:22",
        "ar",
    )
    assert "النوع: شراء" in body
    assert "مقترح: 2026-12-26 15:22" in body
    assert "Reorder A before the week ends." in body, "the person's own summary stays as written"


def test_an_english_reader_gets_the_stored_message_unchanged():
    from app.core.text import localise_notification

    text = "A decision is waiting for your approval: Buy more A"
    assert localise_notification(text, "en") == text


# --- the switch and the buttons the sweep found dead ------------------------


def _asset(api_client, name: str) -> str:
    response = api_client.get("/assets/" + name)
    assert response.status_code == 200, response.text
    return response.text


def test_the_language_switch_is_wired_where_app_js_is_not_loaded(api_client):
    body = _asset(api_client, "lang.js")
    assert "addEventListener(\"click\", toggle)" in body, "the button had no handler at all"
    assert "/api/v1/me/preferences" in body, "the choice is saved, not only shown"


def test_the_language_switch_is_wired_once_per_page(api_client):
    """Two handlers flipped it twice: the cookie ended where it started."""

    for name in ("lang.js", "shell.js", "app.js"):
        body = _asset(api_client, name)
        assert "DAHEMA_LANG_WIRED" in body, name


def test_the_alert_table_uses_latin_digits_and_translated_words(api_client):
    body = _asset(api_client, "alerts.js")
    assert "ar-EG" not in body, "Arabic-Indic digits beside Latin ones read as another number"
    assert "alerts.state" in body and "alerts.level" in body


def test_destructive_row_buttons_ask_in_page_and_are_translated(api_client):
    body = _asset(api_client, "analytics.js")
    assert "window.confirm(\"Delete the KPI" not in body
    assert "DAHEMA_UI.confirm" in body
    assert 't("kpi.delete")' in body and 't("kpi.history")' in body


def test_a_big_file_is_counted_before_it_is_sent(api_client):
    """A 250,000-row upload ran for forty seconds and answered nothing."""

    body = _asset(api_client, "data.js")
    assert "function countRows" in body
    assert "220000" in body, "ten per cent of slack over the 200,000-row limit"
    assert 't("data.tooManyRows")' in body
    assert body.index("countRows(file)") < body.index("sendUpload(file")


def test_the_source_row_uses_the_one_date_format(api_client):
    body = _asset(api_client, "sources.js")
    assert "DAHEMA_DATE.format" in body
    assert "when.toLocaleString()" not in body, "the cell must use the app's one date format"


def test_the_report_name_placeholder_follows_the_language(api_client, session):
    from conftest import sign_in_for_pages

    sign_in_for_pages(api_client, session)
    page = api_client.get("/reports")
    assert page.status_code == 200
    assert 'data-i18n-placeholder="reports.namePlaceholder"' in page.text


def test_the_timezone_is_a_list_not_a_free_text_box(api_client, session):
    from conftest import sign_in_for_pages

    sign_in_for_pages(api_client, session)
    page = api_client.get("/settings").text
    start = page.index('id="timezone"')
    block = page[max(0, start - 60):start + 400]
    assert "<select" in block, "a mistyped zone used to fall back to UTC without a word"
    assert "Africa/Cairo" in block


def test_the_sweep_summary_uses_latin_digits_and_translated_words(api_client):
    body = _asset(api_client, "alerts.js")
    assert 'word("alerts.level"' in body
    assert "number(item.observed_value)" in body


def test_a_scenario_delete_asks_first(api_client):
    body = _asset(api_client, "planning.js")
    assert "DAHEMA_UI.confirm" in body
    assert "plan.delete.title" in body


# --- the final review's twelve items ----------------------------------------


def test_the_language_switch_is_wired_only_once_on_signup(api_client):
    body = _asset(api_client, "signup.js")
    assert 'addEventListener("click"' not in body, "lang.js owns the switch"
    assert "DAHEMA_LANG_WIRED" in _asset(api_client, "lang.js")


def test_a_new_account_starts_in_cairo_time():
    from app.modules.identity.preferences import DEFAULTS

    assert DEFAULTS["timezone"] == "Africa/Cairo", (
        "UTC made every export print two hours behind the page"
    )


def test_a_source_keeps_the_reason_it_failed(api_client, owner_headers):
    created = api_client.post(
        "/api/v1/data/sources",
        headers=owner_headers,
        json={
            "name": "Bad host again",
            "kind": "postgresql",
            "host": "db.invalid",
            "port": 5432,
            "database": "qadb",
            "username": "qa",
            "password": "not-a-real-password",
        },
    )
    if created.status_code == 422 and "secret key" in created.text:
        pytest.skip("this deployment has no secret key, so a source password cannot be stored")
    assert created.status_code == 201, created.text
    source_id = created.json()["id"]
    api_client.post(
        "/api/v1/data/sources/%s/test" % source_id,
        headers=owner_headers,
        cookies={"dahema_lang": "ar"},
    )
    listed = api_client.get("/api/v1/data/sources", headers=owner_headers).json()
    row = [item for item in listed["sources"] if item["id"] == source_id][0]
    assert row["last_test_ok"] is False
    assert row["last_test_message"], "the row must keep the reason it failed"
    assert "قاعدة البيانات" in row["last_test_message"]


def test_the_number_format_is_one_format_everywhere(api_client):
    for name in ("decisions.js", "alerts.js", "executive.js"):
        body = _asset(api_client, name)
        assert '"ar-EG"' not in body, name


def test_forms_do_not_show_the_browser_s_english_bubbles(api_client):
    page = api_client.get("/login").text
    assert "novalidate" in page
    login_script = _asset(api_client, "app.js")
    assert "login.needBoth" in login_script


def test_the_zone_list_follows_the_page_language(api_client, session):
    from conftest import sign_in_for_pages

    sign_in_for_pages(api_client, session)
    page = api_client.get("/settings").text
    assert 'data-ar="القاهرة"' in page
    script = _asset(api_client, "settings.js")
    assert "applyZoneLabels" in script
    assert 'document.documentElement.lang === "ar"' in script, (
        "the zone labels follow the page, not a stale cookie"
    )


def test_the_order_state_and_the_model_names_are_words(api_client):
    decisions = _asset(api_client, "decisions.js")
    assert "orderState(" in decisions
    assert "decisionTitle(" in decisions
    planning = _asset(api_client, "planning.js")
    assert "modelLabel(" in planning
