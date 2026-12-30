# Feature matrix

The fifteen modules the master prompt names, against what this repository
actually contains on 2026-12-30. Status is one of **Built**, **Partial**,
**Not built**. Evidence names the file, route, page or test that proves it, and
`backend/tests/test_docs_match_code.py` fails the build if a path written in the
documentation is not a route.

| # | Module | Status | What exists | What is missing |
| --- | --- | --- | --- | --- |
| 1 | Overview dashboard | Built | `/` and `/executive`: imported datasets, quality, KPI cards with their definitions and formulas, the monthly trend, period filter, saved views, audit trail. `backend/app/api/routes/overview.py`. | Branch and department filters, because those screens do not exist yet. |
| 2 | Data Management Center | Built | CSV, XLSX and JSON upload (single sheet or whole workbook), type detection, quality report, cleaning, column operations, column mapping, import history, deletion, re-import. `backend/app/api/routes/data.py`, `backend/app/modules/data/`. | A REST ingestion connector. SQL Server and XLS are not read. |
| 3 | Data Quality Center | Partial | Quality score, missing cells, duplicates, invalid types, a plain-language issue list, corrections proposed as decisions and applied only when approved. `backend/app/modules/data/corrections.py`, `/quality`. | A separate centre with referential-integrity checks, outlier detection, quality trends over time and lineage. |
| 4 | Analytics Studio | Built | Query builder (group by, aggregate, filter, six chart types), saved queries, drill-down to the rows behind a number, KPI cards. `/analytics`, `backend/app/modules/analytics/`. | A SQL console. |
| 5 | KPI management | Built | User-defined KPIs with versions, targets and thresholds, so a changed definition does not rewrite history. `backend/app/modules/analytics/kpis.py`, `/api/v1/analytics/kpis`. | Per-KPI owner and department assignment. |
| 6 | Forecasting Center | Built | Five models (naive, seasonal naive, linear trend, Holt, regression), holdout scoring, MAE and MAPE, the chosen model and its parameters, a stated range, an explicit projection note. Scored on real published series in `docs/FORECAST_REAL_DATA.md`. | Per-SKU demand forecasting; a model registry. |
| 7 | Optimization Engine | Built | Linear programme over budget and storage constraints with a simplex written here, objective, binding constraints, sensitivity, solver status, saved assumption sets and a comparison of two of them. `backend/app/api/routes/optimization.py`, `/planning`. | Integer programming; multi-period plans. |
| 8 | Decision Intelligence Center | Built | Detection from the data, proposals with frozen evidence, approval by a named person with the right role, assignment, start, completion with a measured outcome, revisions, an expiry window, notification of approvers, and a purchase order prepared and confirmed as separate acts. `/decisions`, `backend/app/modules/decisions/`. | A supplier directory; automatic retry of a failed order message. |
| 9 | Reports & Exports | Built | Frozen reports, section choice (KPIs / forecast / quality), CSV, XLSX with three sheets, a PDF written by this repository, a ready-to-send `.eml`, sending when a mail transport is configured, and scheduled delivery with every attempt kept. `/reports`, `backend/app/api/routes/reports.py`, `delivery.py`. | Custom report templates beyond the section choice; a retention policy; a share link. |
| 10 | Alerts & Notifications | Built | Threshold rules per KPI, a sweep that raises warning and critical events, acknowledgement, an in-app list, and notification messages with their delivery status. `/alerts`, `backend/app/api/routes/alerts.py`, `notifications.py`. | Per-user delivery preferences by severity. |
| 11 | Multi-tenant organisation management | Partial | Organisations, memberships, seven system roles, invitations with acceptance, tenant isolation enforced in the service layer and tested by attempting cross-tenant reads. | Branch and department screens; organisation profile editing; subscription metadata. |
| 12 | User & role management | Built | Seven system roles, permissions enforced per route, invitations, member suspension and reactivation, role changes, password reset, session listing and revocation, password change that closes every other session. `/members`, `backend/app/api/routes/members.py`, `auth.py`. | Custom roles created in the interface. |
| 13 | Audit & security | Built | Append-only audit log, Argon2id, httpOnly cookies with CSRF, CSP and the other security headers, rate limiting on the sensitive routes with counters in the database, session idle timeout and rotation, a pinned lock file, a dependency-free PDF writer. `docs/SECURITY.md`. | No 2FA, no penetration test, no external security audit. |
| 14 | System settings | Built | Language with real RTL, timezone, date format and currency per user, environment configuration, public base URL, cookie flags, session lifetimes. `/api/v1/me/preferences`. | A theme setting. |
| 15 | API & integrations | Built | OpenAPI at `/docs`, consistent error envelope, request ids, `/api/v1` prefix, cursor pagination, API keys shown once and revocable, signed webhooks with per-webhook secrets and delivery history, PostgreSQL and MySQL as data sources. | A REST ingestion connector; OAuth connectors to third-party services. |

## Reading this table

Nothing marked Partial is presented as complete in the interface: a page that
cannot do something says so, and a figure whose input is missing prints "Not
available" rather than zero. The remaining gaps are the work of Phases 2 to 7 in
`docs/DEVELOPMENT_ROADMAP.md`.
