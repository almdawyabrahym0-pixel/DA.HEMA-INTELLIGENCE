# Final QA report

What was tested, what it showed, and what is still open. Every number below was
produced by a command that ran; nothing here is projected or assumed. Where a
check could not be run, the row says BLOCKED and why, and no row is turned into
a pass because it would be convenient.

Environment: one uvicorn process, one worker, SQLite database at `/tmp/ui2.db`
with the demo organisation, local Chrome over the DevTools protocol, signed in
as `owner@ui.test`. The live Railway deployment was read only throughout: two
GET requests, no writes, no scanners, no load tests.

## Status of the ten phases

| Phase | What it covers | Status | Evidence |
| --- | --- | --- | --- |
| 0 | Review and plan | PASS | `QA_MASTER_PLAN.md`, `TEST_CASES.md` (92 cases) |
| 1 | Functional testing | PASS | `FUNCTIONAL_TEST_REPORT.md`; nine unused imports removed; `BUG_TRACKER.md` opened |
| 2 | API testing (negative and boundary) | PASS | `test_api_negative.py`, 42 tests; `API_TEST_REPORT.md` |
| 3 | Database integrity | PASS | `test_database_integrity.py`, 8 tests; `REGRESSION_TEST_REPORT.md` |
| 4 | Security audit | PASS, with one BLOCKED check | `SECURITY_TEST_REPORT.md`, `docs/SECURITY_REVIEW.md` |
| 5 | Tenant isolation | PASS | `test_tenant_isolation.py`, 16 tests; no cross-tenant access found |
| 6 | UX, responsive and language | PASS after fixes | `UX_TEST_REPORT.md`; 56 page loads in Chrome; BUG-010, BUG-011, BUG-012 fixed |
| 7 | Performance | PASS, measured baseline | `docs/LOAD_TEST.md` |
| 8 | Regression suite | PASS | 570 tests executed, 0 failed, 0 errors, 0 skipped |
| 9 | Production readiness | PASS, with named BLOCKED checks | this report, below |

## Regression suite: the measured totals

The full backend suite was run file by file so each run fits a bounded window,
with a JUnit XML per file, then the XMLs summed. Nothing was skipped, deselected
or marked expected-to-fail.

| Metric | Value |
| --- | --- |
| Test files | 55 |
| Tests collected | 570 |
| Tests executed | 570 (579 after the BUG-007 fix; see `docs/fixes/REGRESSION_RESULTS.md`) |
| Failures | 0 |
| Errors | 0 |
| Skipped | 0 |
| Wall time | about 8 minutes across 5 runs |

Guard tests added during the audit: `test_api_negative.py` (42),
`test_database_integrity.py` (8), `test_tenant_isolation.py` (16),
`test_shell_layout.py` (2, the BUG-010 stylesheet guard).

## Security: what was checked and what it showed

The code-level review is `docs/SECURITY_REVIEW.md`; the tests are in
`test_tenant_isolation.py` and `test_api_negative.py`. Confirmed and fixed:

- SSRF through webhook URLs (BUG-001): loopback, private and cloud-metadata
  targets are refused, with a readable delivery record that cannot be used as a
  probe channel.
- Database URL schemes that hosting platforms export (BUG-002).
- A migration revision id collision that broke a fresh `alembic upgrade` (BUG-003).

Verified as present and correct: Argon2id password storage, session tokens
stored as hashes with revocation checked per request, CSRF tokens required on
state-changing requests and compared in constant time, `HttpOnly` and
`SameSite=Lax` session cookies, CSP without third-party origins, a 25 MB upload
cap read before parsing, and column names for analytics queries validated
against the dataset rather than interpolated into SQL.

Tenant isolation: every tenant-owned resource is scoped from the authenticated
principal, not from the request body, and 16 tests attempt the bypasses
(a foreign id in a path, a foreign id in a payload, a list filter, a report and
an audit read). No cross-tenant read or write succeeded.

BLOCKED, and not counted as passed:

- Dependency CVE audit: no advisory feed is reachable from this environment and
  `pip-audit` is not installable, so no CVE list was produced.
- Session expiry by elapsed time: the 12-hour lifetime is in code and tested at
  the token level, but a real 12-hour wait was not performed.
- Multi-worker rate limiting: one worker only here; the limiter is per-process.

## Frontend: the executed sweep

14 pages x 2 widths (1280, 390) x 2 languages (English, Arabic) = 56 page loads,
headless Chrome over the DevTools protocol, `innerWidth` asserted on every load.
Full detail and screenshots are in `UX_TEST_REPORT.md`.

| Run | Result |
| --- | --- |
| English 1280 | all 14 clean, 0 console errors |
| English 390 before fixes | 11 of 14 overflowed, worst 687 px against 390 |
| English 390 after fixes | all 14 clean, 375-390 px, 0 console errors |
| Arabic 1280 | 13 rtl, `/alerts` came back ltr (BUG-012) |
| Arabic 390 after fixes | 14 rtl, all clean |

`/docs` is the generated API reference and carries no `dir` of its own; it is
excluded from the language check and produced the only console error in the
sweep, one failed asset inside the generated page.

Not covered by this sweep: touch and gesture behaviour, keyboard-only
navigation, screen readers, and real iOS or Android devices.

## Performance baseline

Measured with `scripts/load_test.py`, 8 concurrent clients for 6 seconds each,
one worker, SQLite, client and server on the same machine: `GET /health` 571
requests/s, p95 15 ms; `GET /api/v1/decisions` 163 requests/s, p95 57 ms;
`GET /api/v1/analytics/kpis` 146 requests/s, p95 64 ms. The conditions and the
reproduction command are in `docs/LOAD_TEST.md`. These are not a claim about any
other machine or about a hosted database.

## Production readiness

Ready: schema and migrations apply cleanly to a fresh database, the service
starts with a PostgreSQL URL as well as SQLite, `/health` and `/login` answer in
under half a second on the live deployment, sessions and permissions are
enforced in the service layer, tenant isolation holds under test, and the
regression suite is green.

BLOCKED, and not claimed:

- Live PostgreSQL: no server binary and no Docker in this environment, so the
  PostgreSQL path is exercised by compatibility tests and by the schema
  translation, not against a running server.
- Container image build: no Docker.
- CI run history: the repository token receives 403 on the Actions API, so no
  pipeline result could be read.
- Signed-in session against the live deployment: no credentials for it, and the
  brief forbids bypassing authentication.
- Deployment smoke test after a release: the live site is read only and no
  deploy was performed.

## Open defects

| ID | Severity | Finding | Status |
| --- | --- | --- | --- |
| BUG-007 | MEDIUM | No route or page for a password reset although the service function exists | NOT IMPLEMENTED, named |
| BUG-008 | LOW | No offset or cursor paging on list endpoints; lists are capped by `limit` | OPEN, named |
| BUG-009 | LOW | Nothing enforces uniqueness on a webhook's `secret` column | OPEN, documented |

BUG-001 to BUG-006, BUG-010, BUG-011 and BUG-012 are fixed, and each has a test
or a browser measurement behind it. Full detail is in `BUG_TRACKER.md`.

## What this report does not claim

It does not claim the application is free of defects, and it does not claim full
production readiness: seven checks above are BLOCKED and three defects are open.
It claims that 570 automated tests ran and passed, that the interface was driven
in a real browser at two widths in two languages, that tenant isolation and the
security controls listed were tested rather than assumed, and that every claim
here can be reproduced with the commands in the linked documents.
