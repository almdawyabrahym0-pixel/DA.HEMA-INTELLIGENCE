# Bug tracker

Newest first. Each entry: id, severity, module, what happens, how to reproduce,
status, and the fix or the reason it is not fixed.

| ID | Severity | Module | Finding | Status |
| --- | --- | --- | --- | --- |
| BUG-001 | HIGH | Integrations | A webhook URL could point at a loopback, private or cloud-metadata address, and the delivery record would report what the server saw there (SSRF with a readable channel) | FIXED in `ff700e9`, two tests |
| BUG-002 | HIGH | Configuration | `DAHEMA_DATABASE_URL` refused `postgres://` and `postgresql+psycopg2://`, which are the strings hosting platforms export, so a deployment could stop at start-up | FIXED in `c99933e`, two tests |
| BUG-003 | MEDIUM | Migrations | The webhooks migration reused an existing revision id, so alembic refused the whole chain with "Cycle is detected in revisions" for anyone running it fresh | FIXED in `c092e96`, re-ran upgrade, downgrade and upgrade |
| BUG-004 | MEDIUM | Pages | A refused change showed a generic sentence instead of the API's own reason, because the error envelope is `{"error": {"message"}}` and the pages read `detail` | FIXED in `367f0c8` and `87fce0a` |
| BUG-005 | LOW | Alerts page | The page had no side padding because it did not use the shared page wrapper | FIXED in `4bd3f5c` |
| BUG-006 | LOW | Code quality | Nine unused imports across seven modules | FIXED in this phase |
| BUG-007 | MEDIUM | Authentication | No route or page for a password reset, so a person cannot reset their own password although the service function exists | FIXED and VERIFIED: single-use hashed token (migration `c7a1f3b9d2e5`), `POST /auth/password-reset/request` and `/confirm`, `/reset` page with both languages, `test_password_reset.py` 9 tests, and an end-to-end check in Chrome: new password logs in 200, old password 401, a used token 400, an unknown address still 202 |
| BUG-008 | LOW | API | No offset or cursor paging on list endpoints; lists are capped by `limit` | OPEN, named |
| BUG-009 | LOW | Database | Two webhooks may hold the same `secret` value; nothing enforces uniqueness on that column. Harmless with 32 random bytes, but undocumented | OPEN, documented in the regression report |
| BUG-010 | MEDIUM | Interface | At 390 px the shell header did not wrap: the signed-in identity and the language button were clipped past the right edge, and the page does not scroll sideways so an overflow check misses it | FIXED: a media query at 560 px wraps the bar, verified in Chrome at 390 px (ux-mobile-fixed.png), guarded by test_shell_layout.py |
| BUG-011 | MEDIUM | Interface | At 390 px the decisions page overflowed horizontally: the document scrollWidth was 687 against a 390 px viewport, because a wide table pushed the page sideways even though the header was fixed. The same defect was present on 11 of the 14 pages | FIXED in `9244517`. Tables now scroll inside their panel, a wrapper rule (`*:has(> table)`, `#audit-wrap`) contains a table that sits outside a panel, and the signed-in shell's `.topline`/`.who` wrap. Measured in Chrome: every page scrollWidth <= innerWidth at 390 px and 1280 px, in English and Arabic |
| BUG-012 | MEDIUM | Interface | The alerts, invite and setup pages never applied the saved language: they do not load `app.js`, which is what sets `dir` and translates `data-i18n` text, so in Arabic they rendered left-to-right with English headings while the dictionary held the translations | FIXED in `9244517`: `assets/lang.js` sets `lang`/`dir` and applies `data-i18n` on DOMContentLoaded; loaded by the three pages. Verified in Chrome at 390 px: `/alerts` in Arabic reports `dir=rtl`, heading "التنبيهات", scrollWidth 390 against innerWidth 390 |
