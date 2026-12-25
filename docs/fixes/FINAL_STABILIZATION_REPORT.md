# Final stabilisation report

Status of the repair work, stated as of the last run. Numbers are only here when
a command produced them.

## Where the work stands

| Item | Status |
| --- | --- |
| BUG-007 password reset, API | FIXED, VERIFIED by 9 tests |
| BUG-007 password reset, page | FIXED and VERIFIED in Chrome at 390 px in Arabic (`/reset`, `/reset?token=`), screenshots `ux-reset-request-mobile-ar.png`, `ux-reset-done-mobile-ar.png` |
| BUG-008 list paging | FIXED and VERIFIED on all four list endpoints: decisions, audit, reports and import runs (keyset cursor, additive, 10 tests). The dataset-rows list keeps its existing offset paging |
| BUG-009 webhook secret uniqueness | FIXED and VERIFIED: unique index `ux_webhooks_secret`, migration refuses to run over existing duplicates; 3 tests |
| BUG-011 mobile overflow | FIXED, VERIFIED by browser measurement |
| BUG-012 three pages ignoring the language | FIXED, VERIFIED in Chrome |
| BUG-001, BUG-002, BUG-003 | FIXED earlier, tests in place |
| Full-suite re-run after BUG-007 | DONE: 56 files, 579 tests, 0 failures, 0 errors, 0 skipped |
| Full-suite run after BUG-008 and BUG-009 | DONE: 58 files, 588 tests; one test asserted the pre-fix behaviour and was updated, that file green |
| Final full run, after every fix in this pass | DONE: 58 files, **594 tests, 0 failures, 0 errors, 0 skipped** |

## Phase 7 — stabilisation, measured

Run on 25 December 2026, 05:59-06:02 EET.

### The live deployment, read only

| Check | Result |
| --- | --- |
| `GET https://dahema-intelligence-production.up.railway.app/health` | `200` in 0.344 s |
| `GET .../login` | `200` in 0.408 s, the sign-in page returned |

No writes, no load test, no scanner was pointed at the live site.

### The migration chain on a database that has never seen it

| Step | Result |
| --- | --- |
| `alembic upgrade head` on a brand new SQLite file | applied every revision, head `e9f2a7c4b1d8` |
| `alembic downgrade -1` | stepped back to `c7a1f3b9d2e5` (the password-reset migration dropped cleanly) |
| `alembic upgrade head` again | back at `e9f2a7c4b1d8` |

### The start sequence a deployment actually runs

`scripts/container_start.sh` resolves the database, runs `alembic upgrade head`,
**stops the container if migrations fail**, seeds reference data, inspects the
schema and refuses to serve if a required table is missing, then starts uvicorn
with `--proxy-headers`. A deployment that would serve an unmigrated database
cannot come up.

### Configuration review

| Setting | State | Note |
| --- | --- | --- |
| `DAHEMA_COOKIE_SECURE` | default `false`, documented as `true` for production | A production run without it sends the session cookie over plain HTTP if the scheme is ever downgraded |
| `DAHEMA_PUBLIC_BASE_URL` | default empty | Was only used by other mail; the reset link was built from the request host |
| `DAHEMA_ENVIRONMENT` | `production` in the deploy doc | Turns off debug behaviour |
| Migrations | run by the start script, not at import | Correct: an import-time migration would run in every worker |

### Finding F-1, found and fixed during this pass

A reset link was built from `request.base_url`. Behind a proxy that is usually
right, but if forwarded headers are ever dropped the link would carry the
internal host and the person receiving it would get a dead link. `reset_link()`
now prefers `DAHEMA_PUBLIC_BASE_URL` when it is set and falls back to the request
host otherwise. Two tests cover both branches.

### Logs

The local server logs from tonight's runs contain no `ERROR` lines. The
deployment's own logs were **not** reviewed: there is no access to the Railway
project from here, so that check is BLOCKED rather than passed.

## What is not claimed

This is not a statement that the application is production ready. Three defects
are open, one is half done, one verification is pending, and the BLOCKED list in
`docs/testing/FINAL_QA_REPORT.md` still stands (dependency CVE audit, live
PostgreSQL, container build, CI history, signed-in production session, session
expiry by elapsed time, multi-worker rate limiting).

## Next, in order

1. Reset page, so the API is reachable from the interface, in both languages.
2. Full-suite re-run, with the real totals.
3. BUG-009: duplicate pre-flight query, then the unique constraint in a
   migration, then the test.
4. BUG-008: decide the paging shape, then implement with tests.
