"""The shared navigation component.

Every authenticated page is served through `app.web.shell.render`, which fills
one placeholder with the module links and marks the current page active. These
tests hold that contract: one nav on every page, exactly one active link, the
right one, and no page shipping the raw placeholder.
"""

from __future__ import annotations

import pytest

from app.web.shell import MODULES, NAV_PLACEHOLDER, SIDEBAR_PLACEHOLDER, sidebar, topbar


@pytest.fixture(autouse=True)
def _signed_in_pages(api_client, session):
    """These tests read pages, and pages now need a session (QA-011)."""

    from conftest import sign_in_for_pages

    sign_in_for_pages(api_client, session)


PAGES = (
    ("/app", "overview"),
    ("/executive", "executive"),
    ("/reports", "reports"),
    ("/decisions", "decisions"),
    ("/quality", "quality"),
    ("/sources", "sources"),
    ("/sync", "sync"),
    ("/analytics", "analytics"),
    ("/planning", "planning"),
    ("/settings", "settings"),
)


@pytest.mark.parametrize("path,active", PAGES)
def test_every_page_carries_the_whole_navigation(api_client, path, active):
    body = api_client.get(path).text
    for _key, href, _i18n, label in MODULES:
        assert 'href="%s"' % href in body, (path, href)
        assert label in body, (path, label)


@pytest.mark.parametrize("path,active", PAGES)
def test_exactly_the_current_page_is_marked_active(api_client, path, active):
    body = api_client.get(path).text
    assert body.count('class="active"') == 1, path
    href = dict((key, href) for key, href, _i18n, _label in MODULES)[active]
    assert 'href="%s" class="active"' % href in body, (path, href)


@pytest.mark.parametrize("path,_active", PAGES)
def test_no_page_ships_the_raw_placeholder(api_client, path, _active):
    body = api_client.get(path).text
    assert NAV_PLACEHOLDER not in body
    assert SIDEBAR_PLACEHOLDER not in body


def test_the_overview_sidebar_lists_the_modules_and_its_sections():
    markup = sidebar("overview")
    for _key, href, _i18n, _label in MODULES:
        assert 'href="%s"' % href in markup
    assert 'href="#audit"' in markup
    assert 'class="active"' in markup


def test_the_topbar_carries_the_language_switch_and_the_signed_in_user():
    markup = topbar("reports")
    assert 'id="lang"' in markup
    assert 'id="who"' in markup


def test_every_signed_in_page_uses_one_sidebar(api_client):
    """One shell: the sidebar, the top bar and a breadcrumb on every page.

    Before this, eleven pages rendered the horizontal navigation instead, so the
    product looked like two different products depending on where you were.
    """

    import re

    pages = [
        "/app", "/executive", "/analytics", "/planning", "/reports", "/quality",
        "/sources", "/sync", "/decisions", "/alerts", "/members", "/integrations",
        "/settings",
    ]
    for path in pages:
        response = api_client.get(path)
        assert response.status_code == 200, path
        html = response.text
        assert html.count('class="sidebar"') == 1, "expected exactly one sidebar on " + path
        assert 'class="topline"' in html, "no top bar on " + path
        assert 'class="crumbs"' in html, "no breadcrumb on " + path
        assert 'class="nav-modules"' in html, "no module navigation on " + path
        # Every module link is still there: nothing was removed by unifying.
        assert len(re.findall(r'<a href="/(app|executive|analytics|planning|reports|quality|sources|sync|decisions|alerts|members|integrations|settings|docs)"', html)) >= 14


def test_the_overview_offers_guidance_instead_of_empty_figures(api_client):
    """A brand new organisation must see what to do next, not a wall of zeros."""

    html = api_client.get("/app").text
    assert 'class="welcome"' in html
    assert 'class="quick"' in html
    assert 'id="onboarding"' in html
    assert html.count('class="onboard-steps"') == 1
    # three steps, each with a real destination
    for href in ('href="#data"', 'href="/sources"', 'href="/analytics"'):
        assert href in html


def test_the_onboarding_switch_is_wired_to_the_dataset_list(api_client):
    """data.js decides, app.js shows: a page with data hides the guidance."""

    data_js = api_client.get("/assets/data.js").text
    app_js = api_client.get("/assets/app.js").text
    assert "window.DAHEMA_ONBOARDING" in data_js
    assert "window.DAHEMA_ONBOARDING =" in app_js


def test_the_onboarding_text_is_translated(api_client):
    body = api_client.get("/assets/i18n.js").text
    for key in ("onboard.title", "onboard.sub", "onboard.step1.t", "onboard.step3.go", "welcome.quick.import"):
        assert '"%s"' % key in body
    assert "ابدأ من هنا" in body
