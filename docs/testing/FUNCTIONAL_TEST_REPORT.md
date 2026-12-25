# Functional test report

Phase 1 of the audit: static analysis, code quality, and the functional status
of every module that exists.

## Static checks, and what they showed

| Check | How | Result |
| --- | --- | --- |
| Every module compiles | `python -m compileall backend/app` | exit 0, no syntax error anywhere |
| Bare `except:` clauses | grep across `backend/app` | 0 |
| Broad `except Exception` | grep, then each read | 17, each read: 10 carry `# noqa: BLE001` with a reason, 7 carry a comment explaining why, none swallows silently without recording or reporting |
| TODO / FIXME / XXX / HACK markers | grep, excluding `noqa` lines | 0 |
| Unused imports | AST scan of every module for names imported and never referenced | **9 found and removed** (list below) |
| Broken dependency requirements | `pip check` | "No broken requirements found" |
| Third-party imports covered by `requirements.txt` | AST import scan compared against the requirement list | 12 third-party imports, 0 missing; the name mismatches are `argon2`→`argon2-cffi`, `multipart`→`python-multipart`, `psycopg2`→`psycopg2-binary`, and `starlette`, which arrives with FastAPI |
| Linter | `flake8` and `ruff` | not installed, and the brief says not to add unnecessary dependencies, so the checks above are hand-written AST scans instead. Recorded rather than skipped silently |

## The nine unused imports removed in this phase

| File | Removed |
| --- | --- |
| `api/routes/auth.py` | `secrets` |
| `api/routes/decisions.py` | `OrderNotFoundError as PurchaseOrderNotFoundError` |
| `api/routes/invitations.py` | `current_principal`, and a function-local `secrets` |
| `modules/analytics/forecast.py` | `math` |
| `modules/analytics/kpis.py` | `Iterable` |
| `modules/data/sync.py` | `_mime_type_for` |
| `modules/decisions/detect.py` | `PROPOSED` |
| `modules/optimization/service.py` | `DatasetNotFoundError` |

Each was confirmed unused by counting occurrences in its own file: one, the
import itself. Nothing else changed in those files. After removal the AST scan
reports 0 and the modules compile.

Regression after the removals: 116 tests across the seven files that cover the
touched modules (auth, invitations, sync, forecasting, optimisation, detection,
data) pass with 0 failures and 0 errors.

## Functional status by module

Evidence is the automated test or the screenshot that executed the case; the
case ids are in `TEST_CASES.md`.

| Module | Status | Evidence |
| --- | --- | --- |
| Authentication | PASS for sign-in, wrong password, unknown email, empty form, sign-out, lockout after ten attempts, password policy | `test_api_auth.py`, `test_passwords.py` |
| Authentication: password reset | **NOT IMPLEMENTED at the API** — `identity.auth.reset_password` exists as a service function, but no route and no page calls it, so a person cannot reset a password themselves | grep of `backend/app/api` and `backend/app/web` |
| Authorisation | PASS: every route depends on `require_permission`, the service layer checks again, and refusals are audited | `test_permissions.py` |
| Data management | PASS: CSV, Excel and JSON import, profiling, per-column missing counts, duplicate detection, re-import, replace file, data quality score | `test_api_data.py`, `test_json_ingestion.py`, `test_profiling.py` |
| Data sources | PASS: PostgreSQL, MySQL and SQLite sources, encrypted credentials, connection test, scheduled sync | `test_api_sources.py`, `test_api_sync.py` |
| Analytics | PASS: query builder with a guide per result, saved queries, KPIs with versions, six chart types | `test_api_query_builder.py`, `test_api_kpis.py` |
| Forecasting | PASS: five models compared, error per model, refusal when history is thin, reorder points with the formula printed | `test_forecast_models.py`, `test_reorder_points.py` |
| Optimisation | PASS: linear programme with budget and storage constraints, binding constraint and sensitivity, scenarios compared | `test_simplex.py`, `test_api_optimization.py`, `test_scenarios.py` |
| Decisions | PASS: propose, approve, reject, assign, start, complete with an outcome, revisions, detection, two-step supplier ordering | `test_decision_execution.py`, `test_decision_detection.py`, `test_supplier_execution.py` |
| Reporting | PASS: frozen figures, PDF, CSV, XLSX, email with an honest not-configured path, scheduled delivery | `test_api_reports.py`, `test_pdf.py`, `test_api_mail.py`, `test_report_delivery.py` |
| Alerts | PASS: sweep, one alert per open breach, acknowledgement keeps history, notification to approvers | `test_alerts.py` |
| Notifications | PASS: one per approver, undeliverable message keeps its text and downloads as a file | `test_decision_notifications.py` |
| Integrations | PASS: API keys shown once, scoped, revocable, unable to approve; webhooks signed, recorded, and unable to reach inside the network | `test_api_keys.py`, `test_webhooks.py` |
| Members | PASS: role change, suspension, reactivation, last-owner and self-change guards, audited | `test_members.py` |
| Audit trail | PASS: every privileged action records actor, entity and payload | `test_audit_trail.py` |
| Setup and deployment | PASS for first-run setup and host detection; the container image build is BLOCKED (no Docker) | `test_deployment.py` |

## Not implemented, and therefore not testable

Each of these is in the brief's checklist but does not exist in this build. They
are marked NOT IMPLEMENTED rather than PASS or FAIL:

- A password reset a person can perform: the service exists, no route or page.
- Pagination on list endpoints: several accept `limit`, none accept an offset
  cursor, so a very long list is capped rather than paged.
- Export from the analytics page: reports export to CSV, XLSX and PDF; the
  query builder does not export.
- A supplier directory or a connection to a supplier's ordering system: the
  order leaves as a message to an address a person types.
- Alert rules other than a KPI level, and per-person routing.
- A Playwright suite: the browser work uses Chrome over the DevTools protocol.
- API request rate limiting per key: sign-in is limited, API keys are not.

## What this phase did not do

It did not execute the negative-path API matrix, the tenant isolation matrix,
the frontend sweep, or the performance runs. Those are Phases 2 to 8, and this
report does not claim them.
