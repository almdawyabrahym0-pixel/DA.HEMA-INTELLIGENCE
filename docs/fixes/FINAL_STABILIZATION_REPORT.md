# Final stabilisation report

Status of the repair work, stated as of the last run. Numbers are only here when
a command produced them.

## Where the work stands

| Item | Status |
| --- | --- |
| BUG-007 password reset, API | FIXED, VERIFIED by 9 tests |
| BUG-007 password reset, page | FIXED and VERIFIED in Chrome at 390 px in Arabic (`/reset`, `/reset?token=`), screenshots `ux-reset-request-mobile-ar.png`, `ux-reset-done-mobile-ar.png` |
| BUG-008 list paging | FIXED and VERIFIED for the decisions and audit lists (keyset cursor, additive; 6 tests). Dataset rows and reports lists still page by `limit` only |
| BUG-009 webhook secret uniqueness | FIXED and VERIFIED: unique index `ux_webhooks_secret`, migration refuses to run over existing duplicates; 3 tests |
| BUG-011 mobile overflow | FIXED, VERIFIED by browser measurement |
| BUG-012 three pages ignoring the language | FIXED, VERIFIED in Chrome |
| BUG-001, BUG-002, BUG-003 | FIXED earlier, tests in place |
| Full-suite re-run after BUG-007 | DONE: 56 files, 579 tests, 0 failures, 0 errors, 0 skipped |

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
