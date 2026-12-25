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
| Targeted auth, schema and integrity suite | `pytest test_api_auth.py test_auth_service.py test_password_reset.py test_schema_constraints.py test_database_integrity.py -q --junit-xml` | 56 tests, 0 failures, 0 errors, 0 skipped, 28.2 s |
| Live end-to-end, against a running server | curl on `/api/v1/auth/login` and `/api/v1/auth/password-reset/*` | new password 200, old password 401, used token 400, unknown address 202 with the same body |

## After the BUG-007 fix, the whole suite

Run again file by file with a JUnit XML each, then summed:

| Metric | Before the fix | After the fix |
| --- | --- | --- |
| Test files | 55 | 56 |
| Tests executed | 570 | 579 |
| Failures | 0 | 0 |
| Errors | 0 | 0 |
| Skipped | 0 | 0 |

The nine added tests are `test_password_reset.py`. Nothing regressed: the same
suites that passed before pass now, and the two new endpoints did not disturb the
auth, schema or integrity suites.


## After BUG-008 and BUG-009

The whole suite was run again, file by file, after the paging and the unique
index landed.

| Metric | Value |
| --- | --- |
| Test files | 58 |
| Tests executed | 588 |
| Failures in that run | 1 |
| Errors | 0 |
| Skipped | 0 |

The single failure was `test_database_integrity.py::test_a_duplicate_webhook_secret_is_refused`,
which had been written deliberately to assert the **pre-fix** behaviour and whose
own failure message said: "the schema now enforces unique webhook secrets; update
this test and the docs". It was updated to assert the constraint instead of its
absence, and that file now passes 8/8. The other 587 tests passed in the same
run. Nothing was skipped, deselected or marked expected-to-fail to get there.


## The final run, after paging reached every list endpoint

| Metric | Value |
| --- | --- |
| Test files | 58 |
| Tests executed | 590 |
| Failures | 0 |
| Errors | 0 |
| Skipped | 0 |

Run file by file with a JUnit XML each and summed. This is the run that covers
everything in `BUG_FIX_LOG.md`: the password reset, the cursor paging, the unique
webhook secret, the reset-link host, and the tests that were updated because they
had asserted the pre-fix behaviour.


## The closing run

| Metric | Value |
| --- | --- |
| Test files | 58 |
| Tests executed | 594 |
| Failures | 0 |
| Errors | 0 |
| Skipped | 0 |

The four extra tests over the previous run are the reports and import-runs paging
tests. Reports, data and pagination suites on their own: 86 tests, 0 failures.
