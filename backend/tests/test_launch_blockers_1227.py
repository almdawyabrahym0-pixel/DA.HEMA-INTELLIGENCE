"""The launch blockers from the first-60-seconds review (27 December 2026).

A visitor who had never seen the product opened the site, read the first screen,
pressed the loudest button and imported a file. These tests hold the eight
things that review found: the pricing buttons were inverted, an import error
reached the page as a raw JavaScript parse message, the hero did not say who the
product was for, the phone had unlabelled icons and no menu, the footer had no
terms or privacy or contact, the column mapping looked unmapped while the
engine was reading the columns, some words stayed English on the Arabic page,
and a wide table gave no sign that it scrolls.
"""

from __future__ import annotations

import pathlib
import re

import pytest


PRICE_CSV = (
    "date,product,quantity,unit_price\n"
    "2026-01-05,Tea,3,10\n"
    "2026-01-06,Coffee,2,25\n"
)


def _login(api_client, email: str, password: str) -> dict[str, str]:
    response = api_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def owner(session, seeded):
    from app.modules.identity.auth import create_organization, create_user

    user = create_user(
        session, email="owner@launch.test", full_name="Launch Owner", password="correct horse battery"
    )
    create_organization(session, name="Launch Co", slug="launch-co", owner=user)
    session.commit()
    return {"email": "owner@launch.test", "password": "correct horse battery"}


@pytest.fixture()
def owner_headers(api_client, owner):
    return _login(api_client, owner["email"], owner["password"])


def _pricing_section(html: str) -> str:
    start = html.index('id="pricing"')
    end = html.index("<!-- ================= faq", start)
    return html[start:end]


# --------------------------------------------------------------------------
# 1. Pricing: the loud button belongs to the plan a visitor can actually use
# --------------------------------------------------------------------------


def test_the_primary_pricing_button_is_on_the_plan_that_is_available(api_client):
    section = _pricing_section(api_client.get("/").text)
    assert section.count("btn btn-primary") == 1, "exactly one plan may carry the primary button"
    primary_at = section.index("btn btn-primary")
    assert "pricing.ctaFree" in section[primary_at : primary_at + 220]
    # ...and it goes to sign-up, not to the sign-in page a stranger has no
    # account for.
    assert 'href="/signup"' in section[primary_at : primary_at + 220]
    # The available plan is the one the card styling highlights.
    featured_at = section.index("is-featured")
    assert featured_at < section.index("pricing.p2.name"), "the free plan is the featured card"


def test_the_plans_that_cannot_be_bought_do_not_offer_a_buy_button(api_client):
    section = _pricing_section(api_client.get("/").text)
    planned = section[section.index("pricing.p2.name") :]
    assert "is-disabled" in planned, "a planned plan's button reads as disabled"
    assert 'aria-disabled="true"' in planned
    # The enterprise card offers a way to ask, not a dead end.
    assert 'href="/contact"' in planned
    assert "pricing.talk" in planned
    # The wording that made a planned plan look buyable is gone.
    assert "Use the free plan" not in section


# --------------------------------------------------------------------------
# 2. The hero says who it is for, and the "new feature" badge is gone
# --------------------------------------------------------------------------


def test_the_hero_says_who_the_product_is_for(api_client):
    html = api_client.get("/").text
    assert 'class="announce"' not in html, "the new-feature badge sat above the headline"
    assert 'data-i18n="hero.title"' in html
    dictionary = api_client.get("/assets/i18n.js").text
    assert "For teams that still run on spreadsheets" in dictionary
    assert "لمن لسه بيدير شغله على الإكسل" in dictionary


# --------------------------------------------------------------------------
# 3. The footer carries terms, privacy and a way to write to a person
# --------------------------------------------------------------------------


def test_the_footer_links_the_legal_pages_and_a_contact_route(api_client):
    html = api_client.get("/").text
    for href in ('href="/terms"', 'href="/privacy"', 'href="/contact"'):
        assert href in html, "the footer is missing " + href


@pytest.mark.parametrize(
    "path,heading",
    [("/terms", "terms.title"), ("/privacy", "privacy.title"), ("/contact", "contact.title")],
)
def test_each_legal_page_is_served_with_its_content(api_client, path, heading):
    response = api_client.get(path)
    assert response.status_code == 200, response.text
    assert 'data-i18n="%s"' % heading in response.text
    # The text is in the dictionary, in both languages.
    dictionary = api_client.get("/assets/i18n.js").text
    assert heading in dictionary


def test_the_contact_page_always_offers_a_working_route(api_client):
    page = api_client.get("/contact").text
    assert "<!--CONTACT_MAIL-->" not in page, "the placeholder must be resolved"
    # With no sender configured in the test settings, the public tracker is the
    # route; with one, the page shows a mailto. One of the two always works.
    assert "github.com/almdawyabrahym0-pixel/DA.HEMA-INTELLIGENCE" in page
    assert "mailto:" in page or "contact.issueNote" in page


def test_the_contact_page_shows_the_address_the_server_sends_from(api_client, monkeypatch):
    import app.main as main_module

    settings = api_client.app.state.settings
    monkeypatch.setattr(settings, "smtp_from", "reports@dahema.test", raising=False)
    page = api_client.get("/contact").text
    assert 'href="mailto:reports@dahema.test"' in page
    assert "reports@dahema.test" in page


# --------------------------------------------------------------------------
# 3. An import answer that is a page, not data
# --------------------------------------------------------------------------


def test_the_import_script_reads_the_body_once_and_names_the_problem(api_client):
    script = api_client.get("/assets/data.js").text
    assert "readJson" in script, "the upload must not hand an HTML body to response.json()"
    assert "data.error.page" in script
    dictionary = api_client.get("/assets/i18n.js").text
    assert "data.error.page" in dictionary
    assert "السيرفر رد بصفحة بدل البيانات" in dictionary


def test_the_upload_page_checks_the_list_before_importing_again(api_client):
    script = api_client.get("/assets/data.js").text
    assert "confirmArrived" in script
    assert "data.duplicate" in script
    assert "client_ref" in script, "a retry has to carry the reference of the file it retries"


# --------------------------------------------------------------------------
# 4. A retried upload does not import the same rows twice
# --------------------------------------------------------------------------


def _upload(api_client, headers, content: bytes = PRICE_CSV.encode(), **data):
    files = {"file": ("prices.csv", content, "text/csv")}
    return api_client.post("/api/v1/data/datasets", headers=headers, files=files, data=data or None)


def test_a_retried_upload_returns_the_dataset_the_first_try_created(api_client, owner_headers):
    first = _upload(api_client, owner_headers, client_ref="prices.csv:120:1766000000")
    assert first.status_code == 201, first.text
    second = _upload(api_client, owner_headers, client_ref="prices.csv:120:1766000000")
    assert second.status_code == 200, "a retry answers with the import that already happened"
    assert second.json()["id"] == first.json()["id"]
    listed = api_client.get("/api/v1/data/datasets", headers=owner_headers).json()
    assert listed["count"] == 1, "the same file must not become two datasets"


def test_two_deliberate_uploads_of_one_file_still_import_twice(api_client, owner_headers):
    """A person who uploads a file again on purpose gets a second import."""

    first = _upload(api_client, owner_headers)
    second = _upload(api_client, owner_headers)
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] != second.json()["id"]


# --------------------------------------------------------------------------
# 5. The mapping is filled in from the file, and the figure is not "unavailable"
# --------------------------------------------------------------------------


def test_the_import_links_a_computed_revenue_by_itself(api_client, owner_headers):
    created = _upload(api_client, owner_headers).json()
    assert created["column_roles"] == {"revenue": "quantity*unit_price"}
    analytics = api_client.get(
        "/api/v1/data/datasets/%s/analytics" % created["id"], headers=owner_headers
    )
    assert analytics.status_code == 200, analytics.text
    kpis = {kpi["code"]: kpi for kpi in analytics.json()["kpis"]}
    assert "revenue" in kpis
    assert kpis["revenue"]["available"] is True, "a computed revenue is a real figure"
    assert kpis["revenue"]["value"] == pytest.approx(80.0)


def test_a_file_with_a_revenue_column_keeps_it(api_client, owner_headers):
    content = b"date,product,quantity,unit_price,revenue\n2026-01-05,Tea,3,10,30\n"
    created = _upload(api_client, owner_headers, content=content).json()
    assert created["column_roles"] == {}, "an existing revenue column is read as it is"


def test_the_mapping_panel_says_which_columns_it_linked_itself(api_client, session):
    from conftest import sign_in_for_pages

    sign_in_for_pages(api_client, session)
    page = api_client.get("/app")
    script = api_client.get("/assets/data.js").text
    assert "map-auto-note" in page.text
    assert "data.map.auto" in script
    assert "data.map.nonefound" in script


# --------------------------------------------------------------------------
# 6. The phone: labelled dock icons and a menu in the header
# --------------------------------------------------------------------------


def test_the_phone_header_has_a_menu(api_client):
    html = api_client.get("/").text
    assert 'id="nav-toggle"' in html
    assert 'aria-controls="nav-panel"' in html
    assert 'id="nav-panel"' in html
    script = api_client.get("/assets/landing.js").text
    assert "setOpen" in script and "Escape" in script


def test_the_dock_icons_carry_their_labels_on_a_phone(api_client):
    css = api_client.get("/assets/landing.css").text
    narrow = css[css.index("/* ---------- phones: labelled dock icons") :]
    dock_rule = narrow[narrow.index(".dock-item span") : narrow.index("}", narrow.index(".dock-item span"))]
    assert "clip-path: none" in dock_rule
    assert "position: static" in dock_rule
    assert "flex-direction: column" in narrow


def test_the_phone_hero_leaves_less_dead_space_before_the_first_section(api_client):
    css = api_client.get("/assets/landing.css").text
    narrow = css[css.index("/* ---------- phones: labelled dock icons") :]
    assert "padding-block-end: 88px" in narrow
    assert ".section { padding-block: 56px 64px; }" in narrow


# --------------------------------------------------------------------------
# 7. Words on the Arabic page are Arabic
# --------------------------------------------------------------------------


def test_the_video_button_and_the_email_field_follow_the_language(api_client):
    home = api_client.get("/").text
    assert 'data-i18n-aria-label="hero.play"' in home
    app_script = api_client.get("/assets/app.js").text
    assert "data-i18n-aria-label" in app_script
    for path in ("/login", "/signup", "/reset"):
        page = api_client.get(path).text
        assert 'data-i18n-placeholder="field.email.placeholder"' in page
        assert 'placeholder="you@company.com"' not in page


def test_the_date_fields_say_their_order_in_arabic(api_client):
    app_script = api_client.get("/assets/app.js").text
    assert "data-format" in app_script and "date.format.inline" in app_script
    css = api_client.get("/assets/styles.css").text
    assert 'label[data-format]::after' in css
    dictionary = api_client.get("/assets/i18n.js").text
    assert "يوم/شهر/سنة" in dictionary


def test_every_new_label_has_its_own_arabic(api_client):
    """A key copied from English leaves an English sentence on an Arabic page."""

    import json
    import pathlib

    body = pathlib.Path(__file__).resolve().parents[1] / "app/web/assets/i18n.js"
    text = body.read_text(encoding="utf-8")
    keys = (
        "nav.menu",
        "hero.title",
        "hero.body",
        "footer.legal",
        "footer.terms",
        "footer.privacy",
        "footer.contact",
        "pricing.ctaFree",
        "pricing.talk",
        "field.email.placeholder",
        "date.format.inline",
        "data.error.page",
        "data.error.busy",
        "data.upload.busy",
        "data.duplicate",
        "data.map.auto",
        "data.map.derived",
        "data.map.nonefound",
        "table.scroll",
        "contact.title",
        "contact.sub",
        "contact.mailNote",
        "terms.title",
        "terms.s4.b",
        "privacy.title",
        "privacy.s2.b",
    )
    for key in keys:
        assert '"%s":' % key in text, "missing key " + key
    # The Arabic half of the file is the second object: both halves must carry
    # the key, so it is counted twice.
    for key in keys:
        assert text.count('"%s":' % key) >= 2, "no Arabic for " + key


# --------------------------------------------------------------------------
# 8. A wide table says it scrolls, and its actions stay on screen
# --------------------------------------------------------------------------


def test_a_wide_table_says_it_scrolls_sideways(api_client):
    script = api_client.get("/assets/ui.js").text
    assert "table-scroll-hint" in script
    assert "table.scroll" in script
    css = api_client.get("/assets/styles.css").text
    assert ".table-scroll-hint" in css
    assert "position: sticky" in css
    assert "inset-inline-end: 0" in css
    dictionary = api_client.get("/assets/i18n.js").text
    assert "اسحب أفقيًا تشوف باقي الأعمدة" in dictionary


# --------------------------------------------------------------------------
# 9. The sign-in panel carries the brand identity, in three switchable variants
# --------------------------------------------------------------------------


def test_the_sign_in_panel_offers_three_identity_treatments(api_client):
    page = api_client.get("/login").text
    assert 'data-panel="A1"' in page, "one line picks the treatment the site serves"
    for art in ("art-grid", "art-waves", "art-bars"):
        assert art in page
    assert 'class="panel-monogram"' in page
    assert "Ibrahim Al-Maadawi" in page
    assert 'data-i18n="login.role"' in page
    # No photograph of him anywhere: the monogram is the identity mark.
    assert "<img" not in page.split("<aside")[1]


def test_the_merged_panels_keep_the_words_above_the_art(api_client):
    page = api_client.get("/login").text
    assert 'class="panel-art art-merge"' in page
    assert 'class="panel-scrim"' in page
    css = api_client.get("/assets/auth.css").text
    merged = css[css.index("/* ---------- the two merged panels (A and B) ---------- */") :]
    for variant in ("mergeA", "mergeB"):
        assert 'data-panel="%s"' % variant in merged
    # The art fades upward and a scrim sits between it and the words, so no
    # stroke is at full strength behind a sentence.
    assert 'mask id="mergeMask"' in page
    assert ".panel-scrim" in merged
    assert "radial-gradient(92% 60% at 50% 34%" in merged


def test_the_panel_uses_the_logo_colours_and_stays_behind_the_words(api_client):
    css = api_client.get("/assets/auth.css").text
    panel = css[css.index("/* ---------- the identity panel ---------- */") :]
    assert "var(--electric" in panel, "the orange is the logo's own token"
    assert "var(--navy-900" in panel, "the dark is the site's own black"
    # Invented oranges are not allowed to creep back in, except the 2px lit
    # edge on the chart bars, which is a highlight and never a fill.
    stray = [
        ln
        for ln in panel.splitlines()
        if "#ff8a1e" in ln and 'fill="#ff8a1e"' not in ln and "/*" not in ln and not ln.strip().startswith(("*", "#"))
    ]
    assert not stray, stray
    assert "z-index: 0" in panel
    assert ".auth-panel > * { position: relative; z-index: 1; }" in panel
    # On a phone the panel is a strip: the artwork steps aside.
    narrow = panel[panel.index("@media (max-width: 860px)") :]
    assert ".panel-art," in narrow
    assert "display: none !important" in narrow


def test_d2_serves_the_area_curve_and_not_the_bars():
    """D2 shows one curve; the bar artwork must stay hidden there.

    The D1/D2 rules have to come after the shared merge rules in the file,
    otherwise the later `display: block` wins and D2 shows bars.
    """
    web = pathlib.Path(__file__).resolve().parents[1] / "app/web"
    css = (web / "assets" / "auth.css").read_text(encoding="utf-8")
    block_rule = css.index('.auth-panel[data-panel="D2"] .art-merge,\n')
    hide_rule = css.index('.auth-panel[data-panel="D2"] .art-merge { display: none; }')
    assert hide_rule > block_rule, "the D2 hide rule must come after the shared block rule"
    assert '.auth-panel[data-panel="D2"] .art-area {' in css
    page = (web / "login.html").read_text(encoding="utf-8")
    assert 'class="panel-art art-area"' in page
