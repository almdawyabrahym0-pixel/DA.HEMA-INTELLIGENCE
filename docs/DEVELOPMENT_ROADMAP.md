# Development roadmap

Ordered work, following the phases in the master prompt. Each phase is independently testable and ships with tests and documents that match the code.

## Phase 0 — Inspection and baseline (done)

Nine documents: this one, `PROJECT_AUDIT.md`, `ARCHITECTURE.md`, `FEATURE_MATRIX.md`, `DATABASE_DESIGN.md`, `SECURITY_AUDIT.md`, `API_DOCUMENTATION.md`, `DEPLOYMENT_GUIDE.md`, `CHANGELOG.md`. Baseline recorded at commit `5abeff9`: 281 tests passing, 47 routes, 19 tables.

## Phase 1 — Stability and foundation (next)

1. Security headers middleware: CSP, X-Frame-Options, Referrer-Policy, HSTS when the request is HTTPS.
2. Dependency lock file generated from the pinned versions, and a CI step that fails when it drifts.
3. One error envelope everywhere, including validation errors, so clients see the same shape.
4. Health check that reports database reachability and the migration revision, not only process liveness.
5. Pagination contract for every list endpoint, with a documented default and maximum.
6. A browser smoke test in CI, so a page that stops rendering is caught without a person looking.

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
