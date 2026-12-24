"""The message box and the empty state are one component, used by every page.

Before this, four pages each had their own alert function: two of them used
class names the stylesheet never defined, so an error on the executive page
rendered with no colour at all. These tests keep the single component in place.
"""

from __future__ import annotations

import pytest

PAGES = ("/app", "/executive", "/reports", "/decisions", "/settings")
PAGE_SCRIPTS = ("app.js", "executive.js", "reports.js", "decisions.js", "settings.js")


@pytest.mark.parametrize("path", PAGES)
def test_every_page_loads_the_shared_state_component(api_client, path):
    assert "/assets/ui.js" in api_client.get(path).text


def test_the_component_offers_a_message_box_and_an_empty_state(api_client):
    script = api_client.get("/assets/ui.js").text
    assert "DAHEMA_UI" in script
    assert "function alert(" in script
    assert "function empty(" in script


@pytest.mark.parametrize("script", PAGE_SCRIPTS)
def test_pages_do_not_style_their_own_alerts(api_client, script):
    body = api_client.get("/assets/" + script).text
    assert 'className = "alert " +' not in body, script
    assert 'classList.remove("hidden")' not in body or "DAHEMA_UI" in body, script
