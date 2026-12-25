# Regression results

## Before the stabilisation work

The full suite ran to completion: 55 files, 570 tests, 0 failures, 0 errors,
0 skipped. Measured from JUnit XML per file, summed. Details in
`docs/testing/FINAL_QA_REPORT.md`.

## After the BUG-007 fix

| Check | Command | Result |
| --- | --- | --- |
| New feature tests | `pytest backend/tests/test_password_reset.py -q` | 9 passed |
| Migration chain | `alembic upgrade head` on a fresh database via the test fixture | applied, single head |
| Targeted auth suite | `pytest backend/tests/test_api_auth.py backend/tests/test_auth_service.py -q` | see the run log |

The full-suite re-run after this change is the outstanding item, and it is
reported as outstanding rather than assumed green: a change to the auth routes
and the schema can break tests elsewhere, and only the whole suite proves it did
not.
