"""The two findings from the second visitor round (27 December 2026).

A stranger opened the live site on a laptop-height window and pressed the play
button, then tried to sign up. Two things were wrong:

1. The hero's last line of explanation sat on the arc's bright rim and could not
   be read, and at 1280x720 the primary button fell below the fold.
2. Three words were still English on the Arabic page: the video window's title,
   the close button's accessible name, and the email placeholder on sign-in and
   sign-up. The dictionary had all three in Arabic already; the pages simply
   never applied them: the video dialog is marked up after app.js runs its one
   translation pass, and the sign-in pages load lang.js, which only translated
   text nodes.
"""

from __future__ import annotations

import pathlib
import re

ASSETS = pathlib.Path(__file__).resolve().parents[1] / "app" / "web" / "assets"


def _dictionary() -> str:
    return (ASSETS / "i18n.js").read_text(encoding="utf-8")


def _last_definition(key: str) -> str:
    """The value JavaScript actually ends up with: the last literal wins."""

    matches = re.findall(r'"' + re.escape(key) + r'":\s*"([^"]*)"', _dictionary())
    assert matches, f"{key} is not in the dictionary at all"
    return matches[-1]


# --------------------------------------------------------------------------
# 1. The video window and the sign-in field follow the language
# --------------------------------------------------------------------------


def test_the_video_window_is_marked_up_before_the_script_that_translates_it(api_client):
    """app.js translates once, at parse time. A dialog below it stays English."""

    html = api_client.get("/").text
    dialog = html.index('id="video-modal"')
    script = html.index("assets/app.js")
    assert dialog < script, "the video dialog must be in the page before app.js runs"


def test_the_video_close_button_carries_a_name_the_page_can_translate(api_client):
    html = api_client.get("/").text
    close = html[html.index("data-video-close") :]
    close = close[: close.index(">")]
    assert 'data-i18n-aria-label="app.close"' in close


def test_the_sign_in_pages_translate_their_own_placeholders(api_client):
    """Sign-in, sign-up and reset do not load app.js, so lang.js must do it."""

    script = api_client.get("/assets/lang.js").text
    assert "data-i18n-placeholder" in script
    assert "data-i18n-aria-label" in script
    for path in ("/login", "/signup", "/reset"):
        page = api_client.get(path).text
        if 'id="email"' in page:
            email = page[page.index('id="email"') :]
            email = email[: email.index(">")]
            assert 'data-i18n-placeholder="field.email.placeholder"' in email


def test_the_arabic_dictionary_has_no_english_left_for_those_three(api_client):
    for key in (
        "hero.video.title",
        "hero.video.error",
        "hero.video.open",
        "app.close",
        "field.email.placeholder",
    ):
        value = _last_definition(key)
        assert not re.search(r"[A-Za-z]{3,}", value), f"{key} is still English: {value!r}"


def test_the_video_failure_text_comes_from_the_dictionary(api_client):
    """The one sentence that would still be English when a video fails."""

    script = api_client.get("/assets/hero.js").text
    assert "hero.video.error" in script
    assert "The video could not load in this browser" in script  # last-resort fallback only
    assert "word(" in script


# --------------------------------------------------------------------------
# 2. The hero leaves room for the arc on a laptop window
# --------------------------------------------------------------------------


def test_the_hero_copy_clears_the_arc_on_a_laptop(api_client):
    css = api_client.get("/assets/landing.css").text

    rule_at = css.rindex("padding-top: 100px")
    block = css[rule_at : rule_at + 200]
    assert "padding-block-end: 280px" in block

    # it has to win over the older hero paddings, which sit earlier in the file
    older = css.index("padding-block-end: clamp(200px, 22vh, 260px)")
    assert rule_at > older, "the laptop rule must come after the paddings it replaces"

    # and it must not touch the phone hero
    media_at = css.rindex("@media (min-width: 761px)", 0, rule_at)
    assert media_at != -1


def test_the_hero_is_revealed_without_waiting_for_a_scroll(api_client):
    """At 1280x720 the action row sat just under the sweep line: opacity 0."""

    script = api_client.get("/assets/landing.js").text
    assert '.hero [data-reveal]' in script
    hero_reveal = script[script.index('.hero [data-reveal]') :]
    assert "reveal" in hero_reveal[:80]
