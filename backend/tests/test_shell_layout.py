"""A cheap guard for a defect a browser found.

At 390 px the top bar did not wrap: the signed-in identity and the language
switch were pushed past the right edge and clipped. The page never scrolls
sideways, so an overflow check reported nothing wrong and only a screenshot
showed it.

This test is not a browser test. It reads the stylesheet and asserts the rule
that fixes it still exists, so that someone tidying the CSS cannot silently
reintroduce the defect. The real check is the browser sweep in
docs/testing/UX_TEST_REPORT.md, which is the thing that found it.
"""

from __future__ import annotations

import pathlib
import re

WEB = pathlib.Path(__file__).resolve().parents[1] / "app" / "web"
STYLES = WEB / "assets" / "styles.css"


def test_the_top_bar_wraps_below_a_narrow_width():
    css = STYLES.read_text(encoding="utf-8")
    blocks = re.findall(r"@media\s*\(max-width:\s*(\d+)px\)\s*\{(.*?)\n\}", css, re.DOTALL)
    narrow = [(width, body) for width, body in blocks if int(width) <= 600]
    assert narrow, "no narrow-width media query in the stylesheet"
    wrapping = [
        (width, body)
        for width, body in narrow
        if ".topbar-inner" in body and "flex-wrap: wrap" in body
    ]
    assert wrapping, (
        "the top bar no longer wraps at a narrow width; the identity and the "
        "language switch will be clipped past the right edge again (BUG-010)"
    )


def test_the_identity_is_allowed_to_shrink():
    css = STYLES.read_text(encoding="utf-8")
    assert ".topbar-user" in css
    block = re.search(r"\.topbar-user\s*\{([^}]*)\}", css).group(1)
    assert "min-width: 0" in block, (
        "the identity block must be allowed to shrink, or it will push the "
        "language switch off the edge (BUG-010)"
    )


def test_the_design_tokens_are_defined(api_client):
    """The palette lives in one place: :root. A page or rule that hardcodes a
    brand colour drifts the moment the palette changes."""

    css = api_client.get("/assets/styles.css")
    assert css.status_code == 200
    body = css.text
    for token in (
        "--ink-900: #07111F",
        "--ink-800: #0B1728",
        "--ink-700: #102238",
        "--ink-600: #162B43",
        "--blue-600: #2563EB",
        "--blue-500: #3B82F6",
        "--cyan-500: #06B6D4",
        "--paper: #F8FAFC",
        "--slate-400: #94A3B8",
    ):
        assert token in body, "missing design token: " + token


def test_the_old_token_names_still_point_at_the_palette(api_client):
    """Existing rules use --navy-900 and --electric; they must keep working."""

    body = api_client.get("/assets/styles.css").text
    assert "--navy-900: var(--ink-900)" in body
    assert "--electric: var(--blue-600)" in body
    assert "--cyan: var(--cyan-500)" in body


WEB = pathlib.Path(__file__).resolve().parents[1] / "app" / "web"


def test_every_sidebar_section_link_points_at_a_section_that_exists():
    """BUG-QA-001: two section links pointed at anchors the page does not have.

    Forecasts and Decisions became pages of their own, but the sidebar kept the
    two in-page links to them. Clicking either did nothing, on every page.
    """
    from app.web.shell import OVERVIEW_SECTIONS

    overview = (WEB / "app.html").read_text(encoding="utf-8")
    for href, _i18n, label in OVERVIEW_SECTIONS:
        assert href.startswith("#"), href
        assert 'id="%s"' % href[1:] in overview, (
            "the sidebar section link %r (%s) has no target in app.html, so the "
            "link does nothing when clicked (BUG-QA-001)" % (href, label)
        )


def test_the_section_links_only_appear_on_the_page_that_has_them():
    """BUG-QA-001: the same dead links sat in the sidebar of every other page."""
    from app.web.shell import sidebar

    assert 'class="nav-sections"' in sidebar("overview")
    for active in ("executive", "analytics", "planning", "reports", "quality",
                   "sources", "sync", "decisions", "alerts", "members",
                   "integrations", "settings", "documentation"):
        assert 'class="nav-sections"' not in sidebar(active), (
            "the overview section links are in the sidebar of %r, where their "
            "anchors do not exist (BUG-QA-001)" % active
        )


def test_no_page_repeats_an_element_id():
    """BUG-QA-002: the overview page used the id "kpi-rows" twice.

    The KPI strip's "Rows imported" value and the analytics section's "rows
    behind this KPI" container shared one id, so getElementById always returned
    the first one and the analytics table was written into the small KPI cell.
    """
    for page in sorted(WEB.glob("*.html")):
        ids = re.findall(r'\sid="([^"]+)"', page.read_text(encoding="utf-8"))
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        assert not dupes, "%s repeats these ids: %s (BUG-QA-002)" % (page.name, dupes)


def test_the_overview_page_counts_one_thing_one_way():
    """Review item 3: the page showed "Rows imported 60" in a strip at the top
    and "Records 120" in the panel below it.

    The strip counted the newest dataset and the panel counted the whole
    organisation, so two figures with the same meaning disagreed on one screen.
    The strip is gone; the organisation totals are drawn once, from one
    endpoint. This test fails if a second strip or a second source comes back.
    """

    page = (WEB / "app.html").read_text(encoding="utf-8")
    for stale in ("kpi-datasets", "kpi-rows", "kpi-quality", "kpi-measure"):
        assert 'id="%s"' % stale not in page, (
            "%s is back on the overview page: a dataset-scoped figure sitting "
            "next to the organisation totals" % stale
        )
    assert page.count('id="ov-cards"') == 1, "the organisation totals are drawn in one place"

    script = (WEB / "assets" / "data.js").read_text(encoding="utf-8")
    assert script.count('fetch("/api/v1/overview"') == 1, (
        "every organisation figure must come from the one overview endpoint"
    )


def test_the_overview_lists_its_events_once():
    """Review item 15: "Recent activity" repeated the audit trail's own rows."""

    page = (WEB / "app.html").read_text(encoding="utf-8")
    assert 'id="ov-activity"' not in page, "the event list is repeated on the overview page"
    assert 'id="audit-wrap"' in page, "the audit trail is the one place events are listed"


def _shell_shape(markup: str) -> dict:
    """The direct children of ``.shell`` and whether the divs balance."""

    from html.parser import HTMLParser

    class Walker(HTMLParser):
        void = {
            "area", "base", "br", "col", "embed", "hr", "img", "input",
            "link", "meta", "param", "source", "track", "wbr",
        }

        def __init__(self) -> None:
            super().__init__()
            self.stack: list[str] = []
            self.elements: list[tuple[int, str, list[str]]] = []
            self.open_divs = 0
            self.close_divs = 0

        def handle_starttag(self, tag, attrs):
            if tag in self.void:
                return
            if tag == "div":
                self.open_divs += 1
            classes = (dict(attrs).get("class") or "").split()
            self.elements.append((len(self.stack), tag, classes))
            self.stack.append(tag)

        def handle_endtag(self, tag):
            if tag in self.void:
                return
            if tag == "div":
                self.close_divs += 1
            if self.stack:
                self.stack.pop()

    walker = Walker()
    walker.feed(markup)
    shells = [depth for depth, _tag, classes in walker.elements if "shell" in classes]
    children = []
    if shells:
        depth = shells[0]
        children = [
            (tag, classes)
            for element_depth, tag, classes in walker.elements
            if element_depth == depth + 1
        ]
    return {"children": children, "open": walker.open_divs, "close": walker.close_divs}


def test_every_signed_in_page_keeps_its_body_inside_the_main_column(api_client, session):
    """``.shell`` holds exactly two things: the sidebar and the main column.

    The overview page carried one extra ``</div>``, which closed ``.main`` before
    the body started. The grid then put the body on the next row inside the
    sidebar's 264 px column: the page rendered as a narrow strip below the fold
    with a thousand empty pixels beside it, while every other page was fine. No
    assertion looked at the nesting, so nothing caught it. This one does, on
    every page, so the same slip cannot come back on any of them.
    """

    from app.web.shell import MODULES
    from conftest import sign_in_for_pages

    sign_in_for_pages(api_client, session)
    problems = []
    for _key, href, _i18n, _label in MODULES:
        markup = api_client.get(href).text
        shape = _shell_shape(markup)
        if shape["open"] != shape["close"]:
            problems.append(f"{href}: {shape['open']} <div> against {shape['close']} </div>")
        classes = [" ".join(classes) for _tag, classes in shape["children"]]
        if len(classes) != 2 or "sidebar" not in classes[0] or "main" not in classes[1]:
            problems.append(f"{href}: .shell children are {classes}")
    assert not problems, "shell layout is broken: " + "; ".join(problems)


def test_the_purchase_plan_form_opens_with_valid_values(api_client, session):
    """Both numbers were invalid the moment the page loaded.

    ``step`` counts from ``min``, so ``min=1 step=100`` makes 5000 invalid (the
    nearest valid values are 4901 and 5001) and ``min=1 step=10`` makes 500
    invalid. The browser marked both fields red and refused to submit, so the
    purchase plan could not be run with the numbers the page itself offers.
    """

    import re

    from conftest import sign_in_for_pages

    sign_in_for_pages(api_client, session)
    markup = api_client.get("/decisions").text
    for field, step in (("budget", 100), ("capacity", 10)):
        match = re.search(
            r'<input[^>]*id="%s"[^>]*value="(\d+)"[^>]*min="(\d+)"[^>]*step="(\d+)"' % field, markup
        )
        assert match, f"the {field} input is not shaped as expected"
        value, minimum, step_seen = (int(part) for part in match.groups())
        assert step_seen == step
        assert (value - minimum) % step_seen == 0, (
            f"{field}={value} is not a valid value when min={minimum} and step={step_seen}"
        )


def test_the_planning_dataset_select_keeps_the_choice():
    """Rebuilding the select on every load threw away what was chosen.

    A late response cleared the list and refilled it, so the control fell back
    to the first dataset while the table on screen still showed the forecast of
    another one. The guard is in the source because the defect only appears in a
    browser: the select must be rebuilt only when the list changed, and the
    chosen value carried over.
    """

    script = (WEB / "assets" / "planning.js").read_text(encoding="utf-8")
    start = script.index("function fillDatasets")
    body = script[start : start + 900]
    assert "if (same) return;" in body, "the select is rebuilt even when the list did not change"
    assert "select.value = chosen" in body, "the chosen dataset is not carried over"
