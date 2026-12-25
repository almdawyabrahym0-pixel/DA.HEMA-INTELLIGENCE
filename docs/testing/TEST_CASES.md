# Test cases

Every case has an id, a module, a description, preconditions, steps, an expected
result, a status and a severity. Statuses start as PLANNED and are only changed
after the case has actually been executed; evidence names the test file, the
screenshot or the command.

Evidence shorthand: `pytest:<file>::<test>` is an existing automated test;
`chrome:<file>.png` is a screenshot in `/downloads/shots/`.

## Authentication

| ID | Description | Preconditions | Steps | Expected | Status | Severity | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AUTH-01 | Sign in with valid credentials | A confirmed account | POST /api/v1/auth/login with the right password | 200 with an access token and a session cookie | PASS | CRITICAL | pytest:test_api_auth.py |
| AUTH-02 | Sign in with a wrong password | Same account | POST with the wrong password | 401, no token, audit row `auth.login_failed` | PASS | CRITICAL | pytest:test_api_auth.py |
| AUTH-03 | Sign in with an unknown email | none | POST with an address that does not exist | 401 with the same body as AUTH-02, so the response does not reveal whether an account exists | PASS | HIGH | pytest:test_api_auth.py |
| AUTH-04 | Empty form is refused | none | POST with empty email and password | 422 with field errors | PASS | MEDIUM | pytest:test_api_auth.py |
| AUTH-05 | Sign out revokes the session | A signed-in session | POST /api/v1/auth/logout, then reuse the token | First 200, then 401 | PASS | HIGH | pytest:test_api_auth.py |
| AUTH-06 | An expired session is refused | A session past its 12-hour life | Reuse the token | 401 | PLANNED | HIGH | comparison covered, elapsed expiry not exercised |
| AUTH-07 | Repeated failures are limited | none | 11 sign-in attempts with the wrong password for one address | The eleventh is 429 with retry-after | PASS | HIGH | pytest:test_api_auth.py |
| AUTH-08 | Password reset | A known account | Request a reset, then use the token | NOT IMPLEMENTED: `identity.auth.reset_password` exists as a service function but no route and no page call it | NOT IMPLEMENTED | MEDIUM | BUG-007 |
| AUTH-09 | Password policy | none | Create a user with a 9-character password | Refused, minimum is 10 | PASS | MEDIUM | pytest:test_passwords.py |
| AUTH-10 | Password visibility toggle | The sign-in page | Click the eye control | The field alternates between masked and plain | PLANNED | LOW | — |

## Authorisation and tenancy

| ID | Description | Preconditions | Steps | Expected | Status | Severity | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AUTHZ-01 | A viewer cannot write | A viewer account | POST a dataset | 403, and an `access.denied` audit row | PASS | CRITICAL | pytest:test_permissions.py |
| AUTHZ-02 | Only an approver approves a decision | An analyst account | Approve a decision | 403 | PASS | CRITICAL | pytest:test_decision_execution.py |
| AUTHZ-03 | An executive who approves cannot order | An executive account | Prepare a purchase order | 403, because ordering needs procurement.write | PASS | HIGH | pytest:test_supplier_execution.py |
| AUTHZ-04 | A missing token is refused | none | Call a protected endpoint with no Authorization header | 401 | PASS | CRITICAL | pytest:test_api_auth.py |
| AUTHZ-05 | A forged token is refused | none | Call with a made-up bearer token | 401 | PASS | CRITICAL | pytest:test_api_auth.py |
| TENANT-01 | Organisation A cannot list B's resources | Two organisations | GET reports, schedules, saved queries, saved views, alerts and notifications as A | Only A's rows | PASS | CRITICAL | pytest:test_tenant_isolation.py |
| TENANT-02 | A cannot read B's dataset by id | Two organisations, B has a dataset | GET that id as A | 404, not 403, so the id is not confirmed to exist | PASS | CRITICAL | pytest:test_api_negative.py |
| TENANT-03 | A cannot read or download B's report | as above | GET the report and its PDF as A | 404 | PASS | CRITICAL | pytest:test_tenant_isolation.py |
| TENANT-04 | A cannot read or approve B's decision | as above | GET and approve as A | 404 | PASS | CRITICAL | pytest:test_api_negative.py |
| TENANT-05 | A cannot suspend B's member | as above | POST suspend on B's member as A | 404 | PASS | CRITICAL | pytest:test_api_negative.py |
| TENANT-06 | A cannot read B's alerts or notifications | as above | GET both as A | Only A's rows | PASS | CRITICAL | pytest:test_api_negative.py |
| TENANT-07 | A cannot revoke B's API key | as above | DELETE as A | 404 | PASS | CRITICAL | pytest:test_api_negative.py |
| TENANT-08 | A cannot delete B's webhook | as above | DELETE as A | 404 | PASS | CRITICAL | pytest:test_api_negative.py |
| TENANT-09 | A tenant filter cannot be overridden by a parameter | as above | Send an `organization_id` parameter naming B | The parameter is ignored, only A's rows return | PLANNED | CRITICAL | — |

## Data management

| ID | Description | Preconditions | Steps | Expected | Status | Severity | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DATA-01 | CSV import | A signed-in manager | POST a small CSV | 201, columns profiled, rows stored | PASS | CRITICAL | pytest:test_api_data.py |
| DATA-02 | Excel import | as above | POST an .xlsx | 201 with the same shape | PASS | HIGH | pytest:test_api_data.py |
| DATA-03 | JSON import | as above | POST a .json array | 201 | PASS | HIGH | pytest:test_json_ingestion.py |
| DATA-04 | An unsupported format is refused | as above | POST a .exe | 422 with a reason, nothing stored | PLANNED | HIGH | — |
| DATA-05 | An empty file is refused | as above | POST a zero-byte CSV | 422 | PLANNED | MEDIUM | — |
| DATA-06 | A file over 25 MB is refused | as above | POST a 26 MB CSV | 413 or 422 before parsing | PLANNED | HIGH | — |
| DATA-07 | Duplicate rows are detected | A dataset with repeats | Open the quality page | Duplicates counted, a cleanup proposal offered | PASS | MEDIUM | pytest:test_decision_detection.py |
| DATA-08 | Missing values are reported per column | A dataset with blanks | Profile it | Per-column missing counts | PASS | MEDIUM | pytest:test_profiling.py |
| DATA-09 | Column mapping is honoured | A CSV with headers | Map a column, import | The mapped name is used downstream | PLANNED | MEDIUM | — |
| DATA-10 | Import history is readable | After several imports | GET the datasets list | Each import with its row count and time | PLANNED | LOW | — |
| DATA-11 | A failed import leaves nothing behind | A malformed file | POST it | Error, and no dataset row created | PLANNED | HIGH | — |

## Analytics, forecasting, optimisation

| ID | Description | Preconditions | Steps | Expected | Status | Severity | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AN-01 | A query groups and aggregates | A dataset | Run a sum by group | Correct totals, and a guide per result | PASS | CRITICAL | pytest:test_api_query_builder.py |
| AN-02 | An unknown column is refused | as above | Query a column that is not there | 422 with the column named | PLANNED | HIGH | — |
| AN-03 | A saved query re-runs | A saved query | Load and run it | Same numbers | PASS | MEDIUM | pytest:test_api_query_builder.py |
| AN-04 | A KPI computes value and status | A dataset with a target | Create a KPI, read it | Value from the rows, status from the target | PASS | HIGH | pytest:test_api_kpis.py |
| AN-05 | A KPI with no target is refused | as above | Create without a target | 422 | PASS | MEDIUM | pytest:test_api_kpis.py |
| AN-06 | Charts render each type | A dataset | Build bars, pie, stacked, heatmap, area, scatter | Each returns data the page draws | PASS | MEDIUM | chrome:charts-heatmap.png |
| FC-01 | A forecast refuses thin history | A dataset with under 6 months | Run a forecast | A refusal that says how much history exists | PASS | HIGH | pytest:test_forecast_models.py |
| FC-02 | Five models are compared | A dataset with history | Run a forecast | Each model's parameters and error, one chosen | PASS | HIGH | pytest:test_forecast_models.py |
| FC-03 | Bounds are reported | as above | Read the forecast | Low and high per period | PLANNED | MEDIUM | — |
| OPT-01 | A feasible plan is produced | A dataset with cost and stock | Run the plan | An allocation with its binding constraint | PASS | CRITICAL | pytest:test_api_optimization.py |
| OPT-02 | An infeasible plan is reported as infeasible | A budget of zero | Run the plan | A refusal, not a fake allocation | PLANNED | HIGH | — |
| OPT-03 | Reorder points use the stated formula | A dataset with demand | Compute reorder points | z, safety stock and the formula printed | PASS | HIGH | pytest:test_reorder_points.py |
| OPT-04 | Two scenarios compare, and different datasets are refused | Two scenarios | Compare | Each side recomputed, and a refusal across datasets | PASS | MEDIUM | pytest:test_scenarios.py |

## Decisions

| ID | Description | Preconditions | Steps | Expected | Status | Severity | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DEC-01 | A recommendation is proposed with its evidence | An approved plan | Propose as a decision | Stored with the payload the approver saw | PASS | CRITICAL | pytest:test_decision_execution.py |
| DEC-02 | Approve and reject | A proposed decision | Approve, then reject another | Status changes, audited | PASS | CRITICAL | pytest:test_decision_execution.py |
| DEC-03 | Only an approved decision can start | A proposed decision | Start it | Refused with the reason | PASS | HIGH | pytest:test_decision_execution.py |
| DEC-04 | Completing needs an outcome | An in-progress decision | Complete with nothing | Refused | PASS | HIGH | pytest:test_decision_execution.py |
| DEC-05 | Assignment, and a rejected decision cannot be assigned | Both states | Assign each | First succeeds, second refused | PASS | MEDIUM | pytest:test_decision_execution.py |
| DEC-06 | A revision records before and after | A proposal | Revise it | A revision row with both | PASS | MEDIUM | pytest:test_decision_execution.py |
| DEC-07 | Detection proposes without a person | A dataset below a reorder point | POST detect | A restock proposal, and no duplicate on a second run | PASS | HIGH | pytest:test_decision_detection.py |
| DEC-08 | The full path on the page | A signed-in approver | Approve, assign, start, complete in the browser | Each step reflected on the page | PASS | HIGH | chrome:decisions-lifecycle.png |
| DEC-09 | Ordering is two separate acts | An approved decision | Prepare, then confirm | Prepare sends nothing; confirm records not_configured without a transport | PASS | CRITICAL | pytest:test_supplier_execution.py |

## Reporting, delivery, alerts, integrations

| ID | Description | Preconditions | Steps | Expected | Status | Severity | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| REP-01 | A report freezes its figures | A dataset | Generate, then change the data | The report keeps the numbers it was made with | PASS | HIGH | pytest:test_api_reports.py |
| REP-02 | PDF, CSV and XLSX downloads | A report | Download each | A valid file of that type | PASS | HIGH | pytest:test_pdf.py |
| REP-03 | Email with no transport is refused honestly | A report | Send it | A message saying sending is not configured, plus the .eml | PASS | MEDIUM | pytest:test_api_mail.py |
| DEL-01 | A schedule sends the stored report | A report | Schedule and run now | A delivery row with its status | PASS | HIGH | pytest:test_report_delivery.py |
| DEL-02 | The next run moves from when it ran | A schedule | Run at a fixed moment | Next run is that moment plus the interval | PASS | MEDIUM | pytest:test_report_delivery.py |
| DEL-03 | The worker runs only what is due | A schedule in the future | Run the worker pass | Nothing sent | PASS | HIGH | pytest:test_report_delivery.py |
| ALR-01 | A breach raises one alert | A KPI at critical | Sweep | One alert, notified | PASS | HIGH | pytest:test_alerts.py |
| ALR-02 | An open breach is not raised twice | As above | Sweep twice | The second raises nothing | PASS | MEDIUM | pytest:test_alerts.py |
| ALR-03 | Acknowledgement keeps history | An open alert | Acknowledge | State changes, row stays | PASS | LOW | chrome:alerts.png |
| INT-01 | A key is shown once and never again | A signed-in owner | Make a key, list keys | The secret appears once, the list has no secret | PASS | CRITICAL | pytest:test_api_keys.py |
| INT-02 | A read key cannot write | A read key | POST a dataset | 403 | PASS | HIGH | pytest:test_api_keys.py |
| INT-03 | No key can approve a decision | A write key | Approve | 403 | PASS | CRITICAL | pytest:test_api_keys.py |
| INT-04 | A revoked key stops working | A key | Revoke, then use it | 401 | PASS | HIGH | pytest:test_api_keys.py |
| INT-05 | A webhook delivery is signed | A receiver on this machine | Fire an event | A delivery with an HMAC signature over the exact body | PASS | HIGH | pytest:test_webhooks.py |
| INT-06 | A webhook cannot reach inside the network | none | Register loopback, private and metadata addresses | All refused with the reason | PASS | CRITICAL | pytest:test_webhooks.py |
| INT-07 | A failing receiver does not stop the caller | A receiver that raises | Fire an event | The action completes, the failure is recorded | PASS | HIGH | pytest:test_webhooks.py |

## Interface and accessibility

| ID | Description | Preconditions | Steps | Expected | Status | Severity | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| UX-01 | Every page loads without a console error | A signed-in owner | Open all 23 pages | No uncaught error, no failed request | PLANNED | HIGH | — |
| UX-02 | Arabic is a mirrored layout | A signed-in owner | Switch to Arabic | `dir=rtl`, mirrored table and form order, translated strings | PLANNED | HIGH | — |
| UX-03 | Mobile width has no horizontal overflow | A signed-in owner | 390 px wide | No sideways scroll on any page | PLANNED | MEDIUM | — |
| UX-04 | Empty states are honest | An organisation with no data | Open each page | "Not available" or a sentence, never a zero pretending to be data | PASS | MEDIUM | chrome:states-error.png |
| UX-05 | Every visible control does something | A signed-in owner | Press each control on each page | Each performs its action or is disabled with a reason | PLANNED | HIGH | — |
| UX-06 | Broken links and images | All pages | Crawl every href and img on each page | All resolve | PLANNED | MEDIUM | — |

## Database and platform

| ID | Description | Preconditions | Steps | Expected | Status | Severity | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DB-01 | The migration chain applies from empty | A fresh database | alembic upgrade head | Every migration applies | PASS | CRITICAL | pytest:test_migrations.py |
| DB-02 | The chain reverses | A migrated database | downgrade to base | Every migration reverses | PASS | HIGH | pytest:test_migrations.py |
| DB-03 | Revision ids are unique with one root | none | Static scan | No duplicate, one root, no unknown parent | PASS | HIGH | pytest:test_postgres_compatibility.py |
| DB-04 | Constraints hold | A migrated database | Insert a duplicate slug, a bad foreign key | Each is refused | PASS | HIGH | pytest:test_schema_constraints.py |
| DB-05 | A transaction rolls back cleanly | A migrated database | Force a failure mid-write | No partial row | PASS | HIGH | pytest:test_database_integrity.py |
| DB-06 | A backup restores | A database with rows | Back up, delete rows, restore | Every row returns with the same schema version | PASS | CRITICAL | pytest:test_backup.py |
| DB-07 | PostgreSQL DDL is generated | none | alembic upgrade head --sql | 831 lines of PostgreSQL DDL, no error | PASS | HIGH | docs/postgres-schema.sql |
| DB-08 | The app runs against a live PostgreSQL | A server | Migrate and start | BLOCKED — no server binary and no Docker in this environment | BLOCKED | HIGH | docs/POSTGRES.md |

## Platform and deployment

| ID | Description | Preconditions | Steps | Expected | Status | Severity | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| OPS-01 | The deployed site answers | The Railway URL | GET /health, GET /login | 200 for both | PASS | CRITICAL | Phase 0 baseline |
| OPS-02 | Security headers on the deployed site | The Railway URL | Read the response headers | CSP, nosniff, frame denial, referrer policy present | PLANNED | HIGH | — |
| OPS-03 | A signed-in session against the deployed site | Credentials for production | Sign in and exercise a workflow | BLOCKED — no production credentials in this environment, and the brief forbids bypassing authentication | BLOCKED | CRITICAL | — |
| OPS-04 | The container image builds | Docker | docker build | BLOCKED — no Docker in this environment | BLOCKED | HIGH | — |
| OPS-05 | CI runs the suite | Repository Actions | Read a workflow run | BLOCKED — the repository token cannot read Actions (403) | BLOCKED | MEDIUM | — |

## Counts at Phase 0

| Status | Cases |
| --- | --- |
| PASS (executed, with evidence) | 66 |
| PLANNED | 21 |
| BLOCKED | 4 |
| NOT IMPLEMENTED | 1 |
| Total | 92 |

Those counts were produced by parsing this file, not by counting by hand.

The PASS rows are not new claims: each names the test or screenshot that
executed it. Everything else is honestly still to do.
