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
