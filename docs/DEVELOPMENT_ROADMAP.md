# Development roadmap

Ordered work, following the phases in the master prompt. Each phase is independently testable and ships with tests and documents that match the code.

## Phase 0 — Inspection and baseline (done)

Nine documents: this one, `PROJECT_AUDIT.md`, `ARCHITECTURE.md`, `FEATURE_MATRIX.md`, `DATABASE_DESIGN.md`, `SECURITY_AUDIT.md`, `API_DOCUMENTATION.md`, `DEPLOYMENT_GUIDE.md`, `CHANGELOG.md`. Baseline recorded at commit `5abeff9`: 281 tests passing, 47 routes, 19 tables.

## Phase 1 — Stability and foundation (done, except where noted)

1. Done: security headers on every response — CSP, X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy, and HSTS when the request arrived over HTTPS. `backend/app/core/headers.py`, four assertions in `test_deployment.py`.
2. Done: `requirements.lock`, generated from the installed environment, with a test that fails if any pinned version in `requirements.txt` drifts from it. Transitive versions are now recorded, not implied.
3. Already present and verified: one error envelope for HTTP, validation and unhandled errors (`backend/app/core/errors.py`).
4. Done: `/health/ready` now reports database reachability, the number of tables and the Alembic revision, and answers 503 when a deployed database has no schema.
5. Not done: pagination is per endpoint (`limit`, `offset`) but there is no single documented contract with a default and a maximum in one place. Small, and worth doing with the Phase 4 analytics work that adds more lists.
6. Not done: no browser smoke test in CI yet. The `clean-install` job starts the server and checks `/health` and a form route; it does not render a page.

## Phase 2 — Interface

1. A single navigation component shared by every page, with the module grouping the prompt describes.
2. Consistent empty, loading and error states across the pages.
3. Tables and filters that behave the same everywhere.
4. A real settings page for language, timezone, date format and currency.

## Phase 3 — Data foundation

1. JSON and XLS ingestion alongside CSV and XLSX.
2. A Data Quality Center page: history of quality scores, issue categories, correction approval.
3. SQL source connectors with read-only credentials stored encrypted, starting with PostgreSQL and MySQL.
4. Scheduled synchronisation with a background worker.

## Phase 4 — Analytics

1. A visual query builder over mapped columns, with saved queries.
2. User-defined KPIs with target, owner, department, thresholds and version history.
3. The wider chart set: stacked, pie, area, scatter, heatmap.

## Phase 5 — Intelligence

1. Exponential smoothing and a regression model in the forecasting centre, with a model registry.
2. Reorder point and safety stock formulas in the optimisation engine.
3. Scenario comparison: save two sets of assumptions and compare outcomes.

## Phase 6 — Decisions

1. Issue detection that proposes a decision without a person starting it.
2. Assigned owners, in-progress and completed states, outcome measured after execution.
3. Modification of a proposal with the change recorded.

## Phase 7 — Enterprise operations

1. Alerts and notifications: thresholds, in-app centre, severity, preferences.
2. Organisation management: branches, departments, profile.
3. API keys, webhooks and the first integration connector.
4. Scheduled report delivery.

## Phase 8 — Production readiness

1. PostgreSQL deployment exercised end to end.
2. Load test with a documented ceiling.
3. Penetration test and remediation.
4. Backup and restore procedure for the volume.
