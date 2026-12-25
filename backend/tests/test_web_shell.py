"""The shared navigation component.

Every authenticated page is served through `app.web.shell.render`, which fills
one placeholder with the module links and marks the current page active. These
tests hold that contract: one nav on every page, exactly one active link, the
right one, and no page shipping the raw placeholder.
"""

from __future__ import annotations

import pytest

from app.web.shell import MODULES, NAV_PLACEHOLDER, SIDEBAR_PLACEHOLDER, sidebar, topbar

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
