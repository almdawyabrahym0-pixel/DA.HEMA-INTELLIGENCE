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

1. Done: one navigation component, `backend/app/web/shell.py`. The module list lives there once; every page carries a placeholder that the route fills in, so the current page is marked active in one place. The overview page renders the same links in its sidebar, plus its own in-page sections. `test_web_shell.py`, 17 assertions.
2. Done: one state component, `assets/ui.js`, with a message box and an empty state, loaded by every page. Two pages had been styling alerts with class names the stylesheet never defined, so an error on the executive page rendered with no colour; that is now one `.alert.ok` / `.alert.error` / `.alert.info` set. `test_web_states.py`.
3. Not done: tables and filters still differ between pages. The reports table clips the period column in Arabic at 1280px, and the filter bar is written per page.
4. Done: a real settings page for language, timezone, date format and currency, saved per user and adopted by every page on load.

## Phase 3 — Data foundation

1. Partly done: JSON ingestion is in (`read_json` in `profiling.py`, wired through `read_table`, the upload route, the dataset's recorded MIME type and the import page's file picker). A JSON file must be a list of records or an object holding one under rows, data, records, items or results; the header is the union of field names, a missing field is a missing cell, and a nested object is kept as compact JSON text rather than dropped. 14 tests in `test_json_ingestion.py`. The old binary .xls format is still refused with a message telling the reader to save as .xlsx: parsing it needs a third-party reader, and adding a dependency is a decision worth making on its own rather than inside this change.
2. Partly done: the Data Quality Center page (`/quality`, `GET /api/v1/data/quality`) shows every dataset with the score its last import run measured, the change against the run before it, rows accepted and rejected, and the issue categories with their counts. A dataset that was never run shows no score rather than zero. 6 tests in `test_api_quality.py`. A re-import endpoint (`POST /api/v1/data/datasets/{id}/reimport`) now records a second run against the same dataset, replacing its rows and columns, so the change column and the history mean something; a refused file leaves the previous import untouched. Correction approval is now wired into the decisions module: a correction is measured against the stored rows, proposed with its exact effect, and applied only when a person approves it (`backend/app/modules/data/corrections.py`, `POST /api/v1/data/datasets/{id}/corrections`). Three corrections exist: remove duplicate rows, remove rows missing a named column, and trim whitespace. Nothing imputes a value. The page proposes; the approval happens on /decisions.
3. Partly done: `backend/app/modules/data/sources.py` and `backend/app/api/routes/data.py` register a database source (PostgreSQL, MySQL or SQLite), store its password encrypted with a key derived from the deployment secret, test the connection and record the result, and pull rows into a dataset. A pull is bounded by the database itself (`LIMIT` applied in the query), and a statement that is not SELECT or WITH is refused before it reaches the customer's database. 10 tests in `test_api_sources.py`, run end to end against a real SQLite file. The page that drives it is `/sources` (`sources.html`, `assets/sources.js`): list, add, test and read rows, verified in Chrome against a real SQLite source. Still open: the PostgreSQL and MySQL drivers are pinned in the requirements but the container image build with them is unverified in this environment.
4. Done: `backend/app/modules/data/sync.py` keeps a schedule per dataset (source, table or query, interval, row bound, next run time), reads once when it is created, and replaces that dataset's rows on every run, so the quality history keeps measuring the same dataset. `backend/app/core/worker.py` is one daemon thread started with the app that runs due schedules every 60 seconds, records a failure with its reason and always sets the next attempt; it is off in tests and can be turned off with `DAHEMA_SYNC_WORKER_ENABLED=false`. `POST /api/v1/data/sync/{id}/run` runs one now. 6 tests in `test_api_sync.py`. The page is `/sync` (`sync.html`, `assets/sync.js`): create a schedule, see the next run, run one now, delete one, verified in Chrome against a real SQLite source.

## Phase 4 — Analytics

1. Done: the query builder (`backend/app/modules/analytics/query.py`, `backend/app/api/routes/analytics.py`, `/analytics`). Choose a dataset, group by a column, aggregate another (sum, count, average, min, max), add one filter, run it, and save the query. Every result carries the rows read, the rows matched and the groups found, so the number on screen can be checked. Only columns that exist can be chosen, and a group with no numbers reports nothing rather than zero. 12 tests in `test_api_query_builder.py`; verified in Chrome. A query can carry more than one filter: "Add another filter" adds a row under the first, every row has to match, and the page shows the rows read against the rows matched, so the effect of the extra filter is visible (5 matched with one, 0 with two, in the browser check).
2. Done: user-defined KPIs (`backend/app/modules/analytics/kpi.py`, `/api/v1/analytics/kpis`, the KPI panel on `/analytics`). A KPI is a saved query plus a target, a direction, optional warning and critical levels, an owner and a department. The value is computed from the rows and the status is computed from the value and the target, never stored as a typed label; a value with no measurement is `no_data`, not zero. Every change writes an immutable snapshot into `kpi_versions`, so the history of what a KPI meant is readable. Thresholds are checked for order and must be given as a pair. 9 tests in `test_api_kpis.py`; verified in Chrome.
3. Partly done: the result of a query can be drawn as bars, a pie, a stacked share, or a heatmap. The heatmap comes from a real second grouping (`group_by_2`) computed on the server, with empty cells reported as nothing rather than zero; 4 tests in `test_api_query_builder.py`. Pie, stacked share and heatmap are drawn with SVG and CSS, no chart library and no new dependency. Verified in Chrome. Area and scatter are now in too: area draws the grouped result over its groups in order, and scatter uses `POST /api/v1/analytics/scatter`, which reads two numeric columns, draws one point per row, and counts the rows it cannot draw instead of plotting them at zero. Both verified in Chrome.

## Phase 5 — Intelligence

1. Done: two more models in the forecasting centre, scored the same way as the existing three. `holt` is exponential smoothing with a level and a trend, its alpha and beta chosen by one-step error on the training window; `regression` is least squares on a straight line plus a month-of-year adjustment, falling back to the line when there is not a full cycle to estimate the adjustment from. Every model now reports the parameters it was fitted with. Each forecast writes a row per model into `forecast_fits`, exposed at `GET /api/v1/analytics/forecasts`, so a forecast can be explained afterwards. 8 tests in `test_forecast_models.py`.
2. Done: `backend/app/modules/optimization/reorder.py` and `POST /api/v1/optimize/reorder`. Safety stock is `z * sigma_demand * sqrt(lead_time)` and the reorder point is `mean_demand * lead_time + safety stock`; both formulas are printed with the answer. z comes from a published table of service levels and a level outside the table is refused rather than interpolated, because a made-up z changes how much stock a business holds. 7 tests in `test_reorder_points.py`, with the expected numbers computed by hand in the test.
3. Done: `backend/app/modules/optimization/scenarios.py` and `/api/v1/optimize/scenarios`. A scenario stores inputs only (budget, storage limit, periods); both sides are recomputed at comparison time, so nothing shown can be a stale number. A comparison across two different datasets is refused, because the difference would then be the data rather than the assumptions. 5 tests in `test_scenarios.py`. The page is `/planning`, which carries all three Phase 5 pieces: the forecast with its model table and forecast values, reorder points with z and the formulas, and scenario save/compare.

## Phase 6 — Decisions

1. Issue detection that proposes a decision without a person starting it.
2. Done: a decision now has an owner, an execution state and a measured outcome (`backend/app/modules/decisions/service.py`, `/api/v1/decisions/{id}/assign|start|complete`). Only an approved decision can start; completing needs an outcome value or a note, so a decision cannot be closed silently; a rejected decision cannot be assigned. 8 tests in `test_decision_execution.py`.
3. Done: `POST /api/v1/decisions/{id}/revise` changes a proposal and writes an immutable `decision_revisions` row with the before and the after and an optional note, readable at `/revisions`. An approved decision cannot be revised: changing the numbers under an approval would make that approval mean something nobody agreed to, and the way to change an approved decision is to propose a new one.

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
