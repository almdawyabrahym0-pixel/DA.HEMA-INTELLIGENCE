"""The executive dashboard and analytics pages: one label per control, tables
that stay tables.

Found while polishing the two pages: the builder was a row of bare controls
with the label of one sitting next to the input of another, and every table in
the app carried the class "grid", which the landing page also uses for a CSS
grid container. That took tables out of table layout, so a header row stopped
short of the panel edge.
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


@pytest.fixture()
def executive_html(api_client):
    response = api_client.get("/executive")
    assert response.status_code == 200
    return response.text


def _control_blocks(html):
    return re.findall(r'<div class="ctl">(.*?)</div>', html, re.S)


def test_every_builder_control_has_a_label_pointing_at_it(analytics_html):
    blocks = _control_blocks(analytics_html)
    assert len(blocks) >= 12, "the builder should group its controls"
    for block in blocks:
        label = re.search(r'<label for="([^"]+)"', block)
        assert label, "a control block without a label: %r" % block[:120]
        target = label.group(1)
        assert 'id="%s"' % target in block, (
            "the label points at %s but the control is not in the same block" % target
        )


def test_the_builder_can_hold_more_than_one_filter(api_client, analytics_html):
    """The page offers a way to add a filter, and the script reads every row it
    finds in that place, so a second filter reaches the server."""

    assert 'id="q-filter-add"' in analytics_html
    assert 'id="q-extra-filters"' in analytics_html
    script = api_client.get("/assets/analytics.js").text
    assert "#q-extra-filters .q-filter-extra" in script, "the script never reads the extra rows"
    assert "q-extra-column" in script and "q-extra-value" in script
    assert 'getElementById("q-filter-add")' in script
    assert "addFilterRow" in script


def test_the_executive_filter_bar_labels_its_own_inputs(executive_html):
    blocks = _control_blocks(executive_html)
    assert len(blocks) == 3, "dataset, from and to should each be a labelled control"
    for block, expected in zip(blocks, ("dataset", "start", "end")):
        assert 'for="%s"' % expected in block
        assert 'id="%s"' % expected in block


def test_a_table_with_the_grid_class_stays_a_table(api_client):
    css = api_client.get("/assets/styles.css").text
    assert re.search(r"table\.grid\s*\{\s*display:\s*table", css), (
        "table.grid must opt out of the .grid layout utility, or header rows "
        "stop short of the panel edge"
    )


def test_the_new_control_labels_exist_in_both_languages(api_client):
    body = api_client.get("/assets/i18n.js").text
    for key in (
        "builder.op",
        "builder.filter.value",
        "builder.save.name",
        "builder.result.wait",
        "kpi.field.name",
        "kpi.field.direction",
        "kpi.field.warning",
        "kpi.field.critical",
        "kpi.field.department",
    ):
        assert body.count('"%s"' % key) == 2, "missing a language for %s" % key
    assert "المقارنة" in body and "اسم المؤشر" in body


@pytest.fixture()
def planning_html(api_client):
    response = api_client.get("/planning")
    assert response.status_code == 200
    return response.text


@pytest.fixture()
def quality_html(api_client):
    response = api_client.get("/quality")
    assert response.status_code == 200
    return response.text


def test_every_planning_control_has_a_label_pointing_at_it(planning_html):
    blocks = re.findall(r'<div class="ctl">(.*?)</div>', planning_html, re.S)
    assert len(blocks) >= 10, "planning should group its controls"
    for block in blocks:
        label = re.search(r'<label for="([^"]+)"', block)
        assert label, "a control block without a label: %r" % block[:120]
        assert 'id="%s"' % label.group(1) in block


def test_every_quality_control_has_a_label_pointing_at_it(quality_html):
    blocks = re.findall(r'<div class="ctl">(.*?)</div>', quality_html, re.S)
    assert len(blocks) == 3, "dataset, correction and column should each be labelled"
    for block in blocks:
        label = re.search(r'<label for="([^"]+)"', block)
        assert label and 'id="%s"' % label.group(1) in block


def test_the_quality_table_sits_in_a_panel_like_every_other_table(quality_html):
    start = quality_html.index('id="quality-table"')
    panel = quality_html.rfind('<section class="panel"', 0, start)
    assert panel != -1, "the dataset score table should sit inside a panel"
    assert quality_html.index("</table>", start) > panel
    assert 'data-i18n="quality.datasets.title"' in quality_html


def test_the_dataset_name_and_replace_button_are_separate_elements(api_client):
    """On a phone the two shared one cell and the button was clipped at the
    panel edge in Arabic, where the cell starts at the right."""
    script = api_client.get("/assets/quality.js").text
    assert 'class="ds-name"' in script
    assert "ds-replace" in script
    css = api_client.get("/assets/styles.css").text
    assert re.search(r"#quality-table \.ds-replace\s*\{\s*display:\s*block", css), (
        "the replace button must drop to its own line on a narrow screen"
    )


@pytest.fixture()
def reports_html(api_client):
    response = api_client.get("/reports")
    assert response.status_code == 200
    return response.text


@pytest.fixture()
def decisions_html(api_client):
    response = api_client.get("/decisions")
    assert response.status_code == 200
    return response.text


def test_every_reports_control_has_a_label_pointing_at_it(reports_html):
    blocks = re.findall(r'<div class="ctl">(.*?)</div>', reports_html, re.S)
    assert len(blocks) == 8, "three rows of labelled controls on the reports page"
    for block in blocks:
        label = re.search(r'<label for="([^"]+)"', block)
        assert label, "a control block without a label: %r" % block[:120]
        assert 'id="%s"' % label.group(1) in block


def test_every_decisions_control_has_a_label_pointing_at_it(decisions_html):
    blocks = re.findall(r'<div class="ctl">(.*?)</div>', decisions_html, re.S)
    assert len(blocks) == 6, "two rows of labelled controls plus the detect row"
    for block in blocks:
        label = re.search(r'<label for="([^"]+)"', block)
        assert label and 'id="%s"' % label.group(1) in block


def test_the_decision_table_lets_its_action_column_wrap(api_client):
    """The action buttons used to spill into the neighbouring cells."""
    css = api_client.get("/assets/styles.css").text
    assert re.search(r"#dec-table td:last-child[^{]*\{[^}]*white-space:\s*normal", css)


def test_the_saved_reports_table_keeps_its_action_column_inside_the_panel(api_client):
    """It was as wide as its five download buttons on one line, so the panel cut
    the last column and the header read "DOWNLOA"."""
    css = api_client.get("/assets/styles.css").text
    assert re.search(r"#reports-table td:last-child[^{]*\{[^}]*max-width:\s*250px", css)
    html = api_client.get("/reports").text
    start = html.index('id="reports-table"')
    assert "table-wrap" not in html[max(0, start - 200):start], (
        "the reports table must size to the panel, not to max-content"
    )


@pytest.fixture()
def integrations_html(api_client):
    response = api_client.get("/integrations")
    assert response.status_code == 200
    return response.text


@pytest.fixture()
def members_html(api_client):
    response = api_client.get("/members")
    assert response.status_code == 200
    return response.text


def test_every_integrations_control_has_a_label_pointing_at_it(integrations_html):
    blocks = re.findall(r'<div class="ctl">(.*?)</div>', integrations_html, re.S)
    assert len(blocks) == 3, "key name, scope and webhook URL are labelled controls"
    for block in blocks:
        label = re.search(r'<label for="([^"]+)"', block)
        assert label and 'id="%s"' % label.group(1) in block


def test_the_webhook_event_boxes_say_what_they_are(integrations_html):
    assert 'data-i18n="hooks.events"' in integrations_html
    body = integrations_html
    label_at = body.index('data-i18n="hooks.events"')
    boxes_at = body.index('id="hook-events"')
    assert label_at < boxes_at, "the label belongs above the event checkboxes"


def test_a_members_row_shows_its_state_as_a_state(members_html, api_client):
    script = api_client.get("/assets/members.js").text
    assert "state-pill" in script and "state-ok" in script and "state-off" in script
    css = api_client.get("/assets/styles.css").text
    assert ".state-pill" in css and ".pill-ok" not in css, (
        ".pill is the role chip in the top bar; the member state needs its own class"
    )


def test_the_control_bearing_tables_become_cards_on_a_phone(api_client):
    css = api_client.get("/assets/styles.css").text
    assert ".cards-mobile thead { display: none; }" in css
    for page, table_id in (("/members", "members-table"), ("/integrations", "keys-table"), ("/integrations", "hooks-table")):
        html = api_client.get(page).text
        assert 'class="grid cards-mobile" id="%s"' % table_id in html, table_id


def test_the_shared_ui_layer_offers_toasts_dialogs_and_skeletons(api_client):
    script = api_client.get("/assets/ui.js").text
    for name in ("toast:", "confirm:", "skeleton:", "clearSkeleton:"):
        assert name in script, name
    css = api_client.get("/assets/styles.css").text
    for selector in (".toast-stack", ".dialog-backdrop", ".skeleton-bar", "[data-tip]"):
        assert selector in css, selector


def test_destructive_actions_ask_first(api_client):
    members = api_client.get("/assets/members.js").text
    suspend_at = members.index("/suspend")
    assert members.rindex("ask({", 0, suspend_at) != -1, (
        "suspending a person must go through the confirmation dialog"
    )
    integrations = api_client.get("/assets/integrations.js").text
    for call in ("/api-keys/", "/webhooks/"):
        at = integrations.index(call)
        assert integrations.rindex("ask({", 0, at) != -1, call
    reports = api_client.get("/assets/reports.js").text
    assert "confirm.deleteReport.title" in reports


def test_a_successful_action_also_raises_a_toast(api_client):
    for page in ("members", "reports", "integrations"):
        script = api_client.get("/assets/%s.js" % page).text
        assert "DAHEMA_UI.toast" in script, page
