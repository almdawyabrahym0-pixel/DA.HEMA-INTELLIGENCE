# Root cause analysis

Each confirmed defect, what actually caused it, and what was ruled out. The rule
applied throughout: a symptom that stops showing is not evidence that the cause
was found.

## BUG-007 — password reset missing

**Symptom.** No reset route, no reset page, a 404 for anyone who tried.
**Ruled out.** "Forgotten feature": the service function `reset_password()`
exists, is tested, and is used by the administrative path. The gap was not the
password write.
**Cause.** That function trusts its caller: it takes an email and a new password
with no proof the requester owns the address. Wiring it to an anonymous endpoint
would have been an account-takeover hole, which is presumably why it was never
wired. What was missing is the proof: a single-use, expiring, hashed token that
travels by mail.
**Fix shape.** Token model plus migration, request endpoint that never reveals
whether an address exists, confirm endpoint that consumes the token and revokes
live sessions. Tested from the outside through the API, not just at the service
level.

## BUG-011 — mobile pages scrolled sideways

**Symptom.** `document.scrollWidth` 687 against a 390 px viewport on
`/decisions`; 11 of 14 pages affected.
**Ruled out.** "One page has a bad table": the same defect appeared on eleven
pages, so it was structural.
**Cause.** Tables wider than the viewport with no scroll container. The first fix
attempt (`display: block; overflow-x: auto` on the table element itself) did not
contain them in Chrome, and re-measuring showed `/app` still at 475 px. Measuring
the overflowing elements' ancestors then showed the remaining overflow came from
the shell top bar (`.who`, 309 px wide ending at 475 px), not from the table.
**Fix shape.** Make the table's container the scroll box, and let the top bar
wrap. Verified by measurement after the change, not by assumption.

## BUG-012 — three pages ignored the chosen language

**Symptom.** `/alerts`, `/invite` and `/setup` rendered left-to-right with
English headings in Arabic.
**Cause.** Those three pages do not load `app.js`, and `app.js` was the only
thing that set `dir` and applied the `data-i18n` dictionary. The translations
existed and were never applied.
**Fix shape.** A small `assets/lang.js` loaded by those pages, which sets
`lang`/`dir` and applies the dictionary on DOMContentLoaded. Verified in Chrome:
`/alerts` in Arabic reports `dir=rtl`, heading "التنبيهات".

## BUG-001 — webhook URLs could reach the internal network

**Symptom.** A webhook URL pointing at loopback, a private range or a cloud
metadata address would be fetched, and the delivery record reported what the
server saw.
**Cause.** The outbound request used the URL as given, with no check on the
resolved address.
**Fix shape.** Resolve first, refuse non-public addresses, and record the refusal
without echoing internal content. Two tests.

## BUG-002 — database URLs that hosts export were refused

**Cause.** An allow-list of URL schemes that did not include `postgres://` and
`postgresql+psycopg2://`, which is what hosting platforms export.
**Fix shape.** Normalise the scheme at start-up instead of refusing it. Two tests.

## BUG-003 — a reused migration revision id

**Cause.** A new migration declared a revision id that already existed, so
alembic refused the whole chain with "Cycle is detected in revisions" for a fresh
database. This is why every new migration in this repository is checked for a
free revision id before it is written, and why the check is now part of the
routine rather than a memory.
