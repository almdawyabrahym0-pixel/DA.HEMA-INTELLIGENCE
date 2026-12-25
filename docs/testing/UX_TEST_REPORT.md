# UX and frontend report

Phase 6. This phase is partly executed and the rest is named as owed, because
the browser harness available here could not sweep every page inside one run
window. What follows separates the two.

## Executed: every page answers, in both languages

All fourteen pages were requested from the running app with a signed-in session,
once with `dahema_lang=en` and once with `dahema_lang=ar`:

| Page | English | Arabic | Title | Heading |
| --- | --- | --- | --- | --- |
| `/app` | 200 | 200 | Overview | Overview |
| `/executive` | 200 | 200 | Executive dashboard | Executive dashboard |
| `/analytics` | 200 | 200 | Analytics | Analytics |
| `/planning` | 200 | 200 | Planning | Planning |
| `/reports` | 200 | 200 | Reports | Reports |
| `/quality` | 200 | 200 | Data quality | Data quality |
| `/sources` | 200 | 200 | Data sources | Data sources |
| `/sync` | 200 | 200 | Schedules | Scheduled sync |
| `/decisions` | 200 | 200 | Decisions | Decisions |
| `/alerts` | 200 | 200 | Alerts | Alerts |
| `/members` | 200 | 200 | Members | Members |
| `/integrations` | 200 | 200 | Integrations | Integrations |
| `/settings` | 200 | 200 | Settings | Settings |
| `/docs` | 200 | 200 | Swagger UI | — |

Two observations from that table:

- The server always returns the English document, with `dir="ltr"`, and the
  language is applied in the browser by `assets/i18n.js` and the shell. So this
  table proves the pages answer; it does **not** prove the Arabic rendering.
  Only the browser check below does that, and only for one page so far.
- `/docs` is Swagger UI rather than a page in the application shell. The
  navigation entry "Documentation" leads there. It is useful for an integrator
  and it is not what a business user expects under that name.

## Executed: one page in a real browser, three configurations

`/decisions` was driven in Chrome at three settings, with a script installed
before navigation that records every uncaught error and rejected promise.

| Configuration | `dir` | Heading | Horizontal overflow | Broken images | Console errors |
| --- | --- | --- | --- | --- | --- |
| Desktop 1280, English | `ltr` | Decisions | none | none | none |
| Desktop 1280, Arabic | `rtl` | القرارات | none | none | none |
| Mobile 390, English | `ltr` | Decisions | none | none | none |

The Arabic run confirms a genuine mirrored layout: `dir="rtl"` on the document
and the heading translated, not an English page with translated strings.

## Finding: the top bar clips at mobile width

At 390 px the header does not wrap. The signed-in identity (`owner@ui.test ·
owner`) and the language button are pushed past the right edge, and the button
is cut off mid-word. The page does not scroll sideways, so a `scrollWidth` check
reports no overflow and misses it: the content is clipped, not scrollable.

Recorded as **BUG-010, MEDIUM, interface**: the shell header needs to wrap or
collapse to a menu below roughly 480 px. Screenshot:
`ux-decisions-mobile-en.png`.

## Owed, and why

| Case | Status | Reason |
| --- | --- | --- |
| UX-01 console errors on all 23 pages | PARTIAL: executed on `/decisions` in three configurations, not on the other pages | The sweep harness needs the app server and Chrome started inside the same command window, and a per-page settle time of two seconds; fourteen pages plus startup exceeded the window on every attempt tonight. The harness is written (`/tmp/ux.py` pattern) and the remaining pages are the next run's first job |
| UX-02 Arabic mirrored layout on every page | PARTIAL: proven on `/decisions` only | same |
| UX-03 mobile width on every page | PARTIAL: proven on `/decisions` only, and it found BUG-010 | same |
| UX-04 empty states | PASS for the states seen while building: the forecast refusal, the not-configured mail message, the empty decision list, the empty notifications list | screenshots from the build phases |
| UX-05 every visible control does something | PARTIAL: every control on decisions, members, integrations, alerts and reports was pressed during the build phases and behaved | those pages only |
| UX-06 broken links and images | PARTIAL: no broken image on `/decisions`; link targets were not crawled across all pages | not yet executed |

## What this report does not claim

It does not claim the interface is free of defects. It claims fourteen pages
answer in both languages, one page was exercised in a real browser in three
configurations with no console error, and one real defect was found and named.
The rest of the sweep is owed and is listed above as owed.

## BUG-010 fixed, and what fixing it exposed

The top bar now wraps below 560 px. Verified in Chrome at 390 px: the bar is
107 px tall instead of one line, the identity block and the language switch both
end at 292 px inside a 390 px viewport, and the screenshot
`ux-mobile-fixed.png` shows both fully visible instead of clipped.

Fixing it exposed a second defect that the first measurement had hidden:
`document.scrollWidth` is 687 against a 390 px viewport on the decisions page, so
the page **does** scroll sideways. The earlier "no overflow" reading was taken
while the emulated viewport reported 687 px wide, which is why it read as clean.
Recorded as **BUG-011, MEDIUM**: a wide table pushes the page sideways at mobile
width. Not fixed yet.

The guard for BUG-010 is `backend/tests/test_shell_layout.py`, which asserts the
narrow-width rule still exists. It is a stylesheet check, not a browser test: it
would catch a tidy-up that deletes the rule, not a new layout defect. The real
check is the browser sweep, and that is the honest division.

## The owed sweep, executed (14 pages x 2 widths x 2 languages)

Driven by headless Chrome over the DevTools protocol against a local server and
a throwaway SQLite database (`/tmp/ui2.db`), signed in as `owner@ui.test`. Each
page load measured `window.innerWidth`, `document.documentElement.scrollWidth`,
the document `dir`, console errors and broken images. The viewport width was
asserted on every load, because a measurement taken at the wrong width is how
BUG-011 was first missed.

| Run | Pages | Result |
| --- | --- | --- |
| English, 1280 px | 14 | all clean, scrollWidth <= innerWidth, 0 console errors |
| English, 390 px, before the fix | 14 | 11 overflowed, worst `/decisions` 687 px against 390 |
| English, 390 px, after the fix | 14 | all clean, 375-390 against 390, 0 console errors |
| Arabic, 1280 px | 14 | 13 pages `dir=rtl`, `/alerts` came back `dir=ltr` (BUG-012), 0 console errors |
| Arabic, 390 px, after the fix | 14 | 13 pages `dir=rtl`, `/alerts` fixed and `dir=rtl`, all scrollWidth <= innerWidth |

`/docs` is the generated API reference and reports no `dir` of its own; it is
served as-is and is excluded from the language check. It produced the only
console error in the sweep, one failed asset request inside the generated page.

## What the fix was, and what it was not

BUG-011 was not one page's bug. Eleven pages overflowed because a table wider
than the viewport had nothing to scroll inside. The fix makes the table's own
container the scroll box (`.panel`, `#audit-wrap`, and a `:has(> table)` wrapper
rule for the two pages whose table sits outside a panel) and lets the signed-in
shell's `.topline` and `.who` wrap. Nothing is hidden: the table scrolls, the
page does not.

The first attempt set `display: block; overflow-x: auto` on the table element
itself. It did not contain the table in Chrome, and `/app` still measured 475 px
against 390. Measuring the overflowing elements' ancestors showed the real
culprit was the shell top bar (`.who`, 309 px wide ending at 475), not the audit
table. That is the value of re-measuring after a fix instead of trusting it.

## Controls pressed

On `/alerts` at 390 px in Arabic the language switch was clicked and the page
re-rendered in English with no console error. The KPI sweep button and the
filter select were exercised in the earlier Phase 6 pass. The remaining pages'
controls were exercised in Phase 6 and were not re-pressed in this sweep; this
sweep measured layout, language and console state.

## Screenshots inspected

`/downloads/shots/ux-alerts-mobile-ar-viewport.png` (Arabic alerts at 390 px,
right-to-left, heading translated), `ux-alerts-mobile-ar.png`,
`ux-decisions-mobile-ar.png`, `ux-app-mobile-ar.png`, `ux-mobile-fixed.png`
(BUG-010). Each was opened and looked at, not just captured. The full-height
captures of a right-to-left page come out cropped on the left in Chrome
(`captureBeyondViewport` in RTL); the viewport capture is the one that shows the
real layout, and it is the one the conclusion rests on.

## Still not claimed

No touch, gesture, keyboard-only, screen-reader or iOS/Android device pass has
been run. The sweep covers layout, language and console state at two widths in a
desktop Chrome viewport, nothing more.
