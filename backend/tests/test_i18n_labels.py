"""Labels a user reads must come from the dictionary, not from the markup.

Found while writing the Arabic customer guide: the aggregation menu, the filter
operators and the invitation button were hardcoded English, so an Arabic user saw
English there while every other label on the page was Arabic.
"""

from __future__ import annotations

import re

import pytest


@pytest.fixture(autouse=True)
def _signed_in_pages(api_client, session):
    """These tests read pages, and pages now need a session (QA-011)."""

    from conftest import sign_in_for_pages

    sign_in_for_pages(api_client, session)



@pytest.fixture()
def analytics_html(api_client):
    response = api_client.get("/analytics")
    assert response.status_code == 200
    return response.text


def test_every_analytics_option_carries_a_translation_key(analytics_html):
    options = re.findall(r"<option[^>]*>[^<]*</option>", analytics_html)
    assert options, "the analytics page should have option menus"
    for tag in options:
        label = re.sub(r"<[^>]+>", "", tag).strip()
        numeric = label.replace(".", "").replace("%", "").isdigit()
        assert "data-i18n=" in tag or numeric, "option without a translation key: %r" % label


def test_the_invitation_button_carries_a_translation_key(api_client):
    page = api_client.get("/invite/example-token")
    assert page.status_code == 200
    assert 'data-i18n="invite.submit"' in page.text


def test_the_dictionary_has_arabic_for_every_new_label(api_client):
    body = api_client.get("/assets/i18n.js").text
    for key in (
        "builder.agg.sum",
        "builder.agg.count",
        "builder.agg.average",
        "builder.agg.min",
        "builder.agg.max",
        "builder.op.equals",
        "builder.op.not_equals",
        "builder.op.greater_than",
        "builder.op.less_than",
        "builder.op.contains",
        "builder.op.is_empty",
        "invite.submit",
    ):
        assert '"%s"' % key in body
    assert "المجموع" in body and "اقبل وادخل" in body
