# Changelog - DA.HEMA Intelligence

All notable changes to this project are recorded here. Format follows
Keep a Changelog; versions follow semantic versioning.

## [Unreleased] - Phase 1 groundwork

### Added

- Identity, tenancy and audit schema: organizations, branches, departments, users, roles, permissions, role_permissions, memberships, invitations, sessions, audit_logs.
- Alembic migrations with an initial revision that creates all eleven tables; downgrade to base removes them.
- Tenant scoping helper (`TenantContext`) that refuses to build a query without an organisation and refuses to move another tenant's row.
- Append-only audit trail with mapper-level guards against UPDATE and DELETE, plus a tenant-scoped reader.
- Password hashing with Argon2id and a minimum length policy.
- Permission catalogue (16 permissions) and seven system roles (owner, administrator, executive, manager, analyst, operational user, viewer), seeded idempotently by `scripts/seed_reference_data.py`.
- SQLite foreign-key enforcement switched on for every connection.
- 48 new tests (76 in total), including migration upgrade and downgrade.

### Added (authentication)

- Login, logout, session revocation and revoke-all, with server-side sessions that store only a SHA-256 hash of the token.
- Session expiry (12 hours), rejection of disabled accounts and suspended memberships, and `last_login_at` tracking.
- Permission enforcement in the service layer (`Principal.require`, `enforce_permission`) with refusals recorded as `access.denied`.
- HTTP surface: `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`, `GET /api/v1/audit`.
- 34 more tests (110 in total), including one test per system role and the two-organisation exit test.
- Windows one-click runner `start.bat` with `START_HERE.txt`.

### Added (bootstrap and website)

- `scripts/create_owner.py`: creates the first organisation and its owner, prompts for the password twice without echo, hashes it with Argon2id, refuses to overwrite an existing account, and supports `--password-stdin` for automated runs.
- `create-owner.bat` for a double-click on Windows, and `start-web.bat` to run the website.
- `website/`: an early Next.js copy of the interface. It is **not** the running application: it is not built, not served and not used by the install path. The interface that runs is `backend/app/web/`, served by FastAPI with no build step. See `website/README.md`.

### Added (password reset and diagnosis)

- `--reset-password` on `scripts/create_owner.py` plus `reset-password.bat`: changes an existing account's password, signs out every open session, refuses an unknown email, and never prints the password.
- `GET /api/v1/meta` now reports `database.driver` and, for SQLite, the absolute `database.path`, so it is obvious which file the API is reading.

### Added (the website that actually renders)

- The API now serves the site: `/` (public page), `/login`, `/app` and `/assets`, from plain HTML, CSS and JavaScript with no build step.
- English default with a full Arabic dictionary and a real RTL layout: the direction attribute flips the page and the CSS uses logical properties, so nothing is merely translated.
- Sign-in posts to the real `/api/v1/auth/login`, keeps the token in sessionStorage and mirrors it to a cookie so a refresh keeps the session.
- The app shell shows the signed-in email and role, KPI placeholders with explicit empty states, and the live audit trail (with a "your role does not include this" panel on 403).
- The service identity moved to `/api/v1/identity`; `/` is now the site.

### Fixed

- A refused request rolled back its own `access.denied` audit record. The refusal is now committed before the 403 is returned.

### Not yet

- PostgreSQL execution of the migrations and row-level security.
- Tables for modules 02-09.
- Password change and invitation acceptance endpoints.

## [0.1.0] - 2026-12-24 - Phase 0 foundation

### Added

- Project structure with separated backend, documentation, infrastructure and scripts.
- FastAPI application factory with configurable settings (`DAHEMA_` environment prefix).
- `GET /` service identity endpoint.
- `GET /health` liveness probe, independent of the database.
- `GET /health/ready` readiness probe performing a real database round trip and returning 503 with the failing component.
- `GET /api/v1/meta` build and capability metadata, including implemented and planned capabilities.
- Structured JSON logging with request correlation.
- `RequestIDMiddleware` that reuses or mints `X-Request-ID` and echoes it on every response.
- One error envelope for HTTP, validation and unhandled errors, with no internal detail leaked to the client.
- SQLAlchemy engine factory supporting SQLite and PostgreSQL URLs.
- Configuration validation: supported database schemes, log levels, API prefix normalisation.
- 28 automated tests across 7 test files, all passing.
- Documentation set: charter, architecture, database design, module specifications, API specification, security design, roadmap, testing strategy, installation guide, user guide, contributing, changelog, phase 0 report.
- `requirements.txt` with pinned, free and open-source dependencies.
- `.env.example`, `.gitignore`.
- `scripts/run_dev.sh`, `scripts/run_dev.ps1`, `scripts/smoke_test.py` (smoke test executed against a live server).
- `docker-compose.yml` and `infrastructure/docker/Dockerfile.api` (written, not executed).
- GitHub Actions workflow for the test suite (written, not executed).

### Not included in this release

- Database schema and migrations.
- Authentication, organisations, roles, permissions.
- Business modules 02-09.
- The Next.js website.
- Any use of PostgreSQL in a running deployment.

## [Unreleased] - Landing page revision, audit and stage review

### Changed

- The served home page was reworked after the design review: larger body and caption type, shorter
  sections, a real screenshot of the signed-in application beside the headline, and new sections for
  a live product preview, how it works, security and trust, pricing plans and an FAQ, in that order.
- Every new section has English and Egyptian Arabic copy; Arabic is a genuine right-to-left layout.
- Pricing is presentational only: no billing system exists, no price is charged, and the plan
  buttons say so.

### Added

- `docs/REPOSITORY_AUDIT.md`: inventory, architecture, schema, endpoint inventory, front end,
  security assessment with the gaps named, test results, technical debt, implemented-versus-planned
  matrix and prioritized roadmap.
- `docs/STAGE_REVIEW.md`: the stage review with the evidence for each of the seven checks.
- `website/README.md`: states that the Next.js copy is not the running application.

### Verified at this stage

- Full suite: 118 tests, 0 failures, 0 errors, no skips.
- Fresh install on an empty database: `alembic upgrade head` (12 tables), reference data seeded
  (16 permissions, 7 roles, 68 role grants), owner created, sign-in succeeded, `/api/v1/audit`
  returned 200 with a token and 401 without one.

## [Unreleased] - Module 02, data management (first slice)

### Added

- `POST /api/v1/data/datasets` (multipart), `GET /api/v1/data/datasets`,
  `GET /api/v1/data/datasets/{id}` and `GET /api/v1/data/datasets/{id}/dashboard`, all requiring
  `data.import` and scoped to the caller's organisation.
- CSV and XLSX reading that never executes a formula: XLSX is read with `data_only=True` cached
  values, CSV through the standard library, with hard limits of 25 MB, 200,000 rows and 200 columns.
- Column type detection, missing values, duplicate rows, a quality score and a plain-language issue
  list.
- `datasets`, `dataset_columns`, `import_runs`, `import_issues` and `dataset_rows` tables in two
  migrations (`f152ba35d929`, `8195ca604040`), both verified up and down on an empty database.
- Drag-and-drop upload, quality report and dashboard panels in the served app, in English and Arabic.
- `docs/DATA_MANAGEMENT.md` and 27 new tests (145 in total).

## [Unreleased] - Analytics KPI layer

### Added

- `GET /api/v1/data/datasets/{id}/analytics` with a period filter, an optional previous-period
  comparison and a monthly series.
- A KPI catalogue where every entry carries a definition, a formula and the columns it used, mapped
  from English and Arabic column names.
- Stock is computed as a level (each item's latest row), not as a sum across rows.
- An unavailable KPI stays empty instead of showing zero.
- `docs/ANALYTICS.md` and eight endpoint tests (173 in total).

## [Unreleased] - Data gaps closed, analytics and forecasting

### Added

- Filling missing values: constant, column mean or most common value, recorded in the cleaning run.
- Column mapping onto business roles, stored per dataset and used by the KPI layer ahead of name
  detection (migration `a98ff88f62f3`).
- Importing every worksheet of a workbook in one action, each sheet as its own dataset.
- Saved views per organisation (migration `57516ec86ce3`).
- Forecasting with three models scored on a holdout window, a chosen model, a range and a plain
  statement that a forecast is a projection with an error (`docs/FORECASTING.md`).
- `docs/ANALYTICS.md`, `docs/FORECASTING.md` and 13 more tests (197 in total).
