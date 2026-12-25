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

STYLES = pathlib.Path(__file__).resolve().parents[1] / "app" / "web" / "assets" / "styles.css"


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
