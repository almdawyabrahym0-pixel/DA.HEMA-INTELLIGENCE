# Current state

**As of 2026-12-30.** This is the honest summary; the phase log below it is the
build history and is kept as it was written, dated at the top of each phase.

- The API, the application pages and the marketing page are served by one
  FastAPI process. The route list is the OpenAPI document at `/openapi.json`.
- Modules 1-15 of the master prompt are built or partly built; the exact state of
  each, with the file or route that proves it, is in `docs/FEATURE_MATRIX.md`.
- The suite is **785 test functions** across 82 files, green on SQLite, and the
  PostgreSQL-only tests in `backend/tests/test_postgres_live.py` run against a
  real PostgreSQL 16 server (locally and in CI).
- Coverage is measured on every push by the `coverage` job: **91%** of
  `backend/app` on 2026-12-30 (8,455 statements, 847 tests passed, 9 skipped),
  and the figure is quoted in `README.md`.
- PostgreSQL is verified, not assumed: the migrations run up, down and up again
  and the product is exercised on it. `docs/POSTGRES.md` records how.
- Forecasting is scored on real published series, not only on synthetic ones:
  `docs/FORECAST_REAL_DATA.md`.
- The dependency set is pinned twice: `requirements.txt` (direct) and
  `requirements.lock` (exact install set, checked in CI).

Where any document disagrees with the code, the code wins and the document is a
bug: `backend/tests/test_docs_match_code.py` checks that every `/api/v1` path
written in the documentation is a route that exists.

---

# Build log

Updated at the end of every phase. Legend: `[x]` done and verified, `[ ]` not
started, `[~]` partly done, `[!]` written but not executed.

## Phase 0 - foundation

- [x] Environment inspection recorded (Python 3.10.12, Node 22.24.0, git 2.34.1, no Docker, no PostgreSQL)
- [x] Repository structure with meaningful modules only
- [x] FastAPI service with application factory
- [x] `GET /` identity endpoint
- [x] `GET /health` liveness endpoint (independent of the database)
- [x] `GET /health/ready` readiness endpoint with a real database round trip
- [x] `GET /api/v1/meta` capability metadata
- [x] Structured JSON logging, request ids, timing header
- [x] One error envelope with no internal detail leaked
- [x] Configuration validation from the environment
- [x] SQLAlchemy engine factory (SQLite and PostgreSQL URLs)
- [x] Virtual environment created and dependencies installed
- [x] 28 automated tests written and passing
- [x] Service started with uvicorn and every route exercised over HTTP
- [x] Smoke test script executed against a live server (7/7 checks)
- [x] Documentation set (12 required documents plus the phase report)
- [x] Windows PowerShell installation guide
- [x] Local git repository with phase commits
- [x] GitHub publication of the commits (verified against the remote)
- [!] Docker Compose stack (written, Docker unavailable to verify)
- [!] GitHub Actions workflow (written, cannot be pushed with a Contents-only token)

## Phase 1 - identity, tenancy, database (groundwork)

- [x] Models for organizations, branches, departments, users, roles, permissions, memberships, invitations, sessions, audit_logs
- [x] Alembic migration creating all eleven tables
- [x] Migration downgrade verified
- [x] Unique constraints, foreign keys, cascade and restrict behaviour verified by tests
- [x] Tenant scoping helper with cross-tenant tests
- [x] Append-only audit trail with UPDATE and DELETE refused
- [x] Argon2id password hashing with a minimum length policy
- [x] Permission catalogue and seven system roles, seeded idempotently
- [x] Login, logout, session revocation (server-side sessions, hashed tokens)
- [x] Permission enforcement in the service layer, one test per system role
- [x] Phase 1 exit test: two organisations, four roles, cross-tenant isolation
- [x] Windows one-click runner (start.bat) and START_HERE.txt
- [x] Owner bootstrap: scripts/create_owner.py and create-owner.bat
- [x] Password reset: --reset-password and reset-password.bat, sessions revoked
- [x] /api/v1/meta reports the absolute database path
- [x] Website served by the API at /, /login and /app, no build step
- [x] English and Arabic with a real RTL layout, rendered and checked in a browser
- [x] Sign-in screen against the real login endpoint; app shell with live audit trail
- [x] start-web.bat no longer needed: the site runs inside the API process
- [x] PostgreSQL run against a real server (2026-12-30, PostgreSQL 16; see docs/POSTGRES.md)
- [ ] Row-level security policies
- [x] Website shell

## Modules

- [ ] 01 Core platform (identity, tenancy, RBAC, audit)
- [ ] 02 Data management
- [ ] 03 Business intelligence
- [ ] 04 Demand intelligence
- [ ] 05 Inventory and supply
- [ ] 06 Procurement and production
- [ ] 07 Finance
- [ ] 08 Intelligence and optimisation engines
- [ ] 09 Decision management
- [~] 10 Security, audit and administration (foundation controls only)

## Surfaces

- [ ] Public website
- [ ] Customer portal
- [ ] Executive dashboard
- [ ] Operational dashboard
- [ ] Super admin portal
- [ ] Arabic RTL interface

## Repository audit

`docs/REPOSITORY_AUDIT.md` records the state of the repository as audited at commit 67931ae:
inventory, architecture, schema, endpoints, front end, security (including the gaps), test results,
technical debt, implemented-versus-planned matrix and the prioritized roadmap. Where any other
document disagrees with the code, the audit is the accurate one until that document is corrected.

## Landing page

The served home page was reworked after the design review: larger type, shorter sections, a real
screenshot of the signed-in application beside the headline, and new sections for a live product
preview, how it works, security and trust, pricing plans and an FAQ. Pricing is presentational only;
there is no billing system and no price is charged.

## Module 02 - data management (in progress)

Landed so far:

- Schema and migration `f152ba35d929`: `datasets`, `dataset_columns`, `import_runs`, `import_issues`,
  every row tenant scoped, upgrade and downgrade verified on an empty database.
- File reading and profiling in `backend/app/modules/data/profiling.py`: CSV through the standard
  library, XLSX through openpyxl in `data_only` mode (cached values only, formulas never evaluated),
  hard limits of 25 MB / 200,000 rows / 200 columns, column type detection, missing values,
  duplicate rows, a quality score and a plain-language issue list. 15 tests.
- Suite at this point: 133 tests, 0 failures.

Delivered since: the upload, list, detail and dashboard endpoints with `data.import` enforced and
tenant scoping in the service; the drag-and-drop upload panel; the quality report; the dashboard with
KPI cards and SVG charts computed from the imported rows; `docs/DATA_MANAGEMENT.md`; 27 tests for this
module. Full suite: 145 tests, 0 failures.

Also delivered: cleaning rules (drop duplicates, drop incomplete) with re-profiling; column rename,
drop and manual type override; worksheet choice for multi-sheet workbooks; import history per dataset;
and issue sentences rendered in the page language from an issue code and its parameters.

Still to build in this module: filling missing values, manual column mapping, importing several
worksheets at once, scheduled imports, and dataset deletion.

## Analytics - KPI layer (first slice)

`GET /api/v1/data/datasets/{id}/analytics` returns KPIs computed from imported rows, each with a
definition, a formula and the columns it used, plus a monthly series and an optional comparison with
the equally long previous period. A KPI whose column is missing is returned as unavailable, never as
zero. The app shows the KPI cards, the period filter and the trend. See `docs/ANALYTICS.md`.

## Analytics and forecasting

- KPI catalogue with definition, formula, columns and source; period filter and previous-period
  comparison; margin KPIs; drill-down to the rows behind a number; executive page; saved views.
- Forecasting: naive, seasonal naive and linear trend, each scored on a holdout window, with the
  winner chosen by measured error and the range stated as a band. See `docs/FORECASTING.md`.
- Data module completed: cleaning by removal or filling, column rename/drop/retype, column mapping
  onto business roles, worksheet choice and whole-workbook import, import history, saved views.
