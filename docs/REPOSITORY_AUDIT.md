# Repository Audit - DA.HEMA Intelligence

Audit date: 2026-12-24. Audited commit: 67931ae (branch `main`).
Method: every statement below was read from the code in this repository or produced by running it.
Nothing here is copied from the original specification, and no capability is listed as present
unless the code that implements it was read.

## A. Repository inventory

| Area | Contents |
| --- | --- |
| `backend/app/api/` | Route modules (`health`, `meta`, `auth`, `audit`) and shared dependencies |
| `backend/app/core/` | Settings, structured logging, error envelope, request id middleware |
| `backend/app/db/` | Engine, session factory, declarative base, database health check |
| `backend/app/modules/identity/` | Models, password hashing, sessions, permissions, roles, seed data, tenancy helpers |
| `backend/app/modules/audit/` | Audit model and append-only writer |
| `backend/app/web/` | The served user interface: `index.html`, `login.html`, `app.html`, `executive.html`, `assets/` (CSS, i18n, JS, two screenshots) |
| `backend/tests/` | 19 test modules plus `conftest.py` |
| `migrations/` | Seven Alembic revisions: identity and audit (`bfeabdab24a7`), data management (`f152ba35d929`, `8195ca604040`, `22fc90b8a803`, `9cbde731ac7d`), saved views (`57516ec86ce3`), column mapping (`a98ff88f62f3`) |
| `docs/` | 13 documents (charter, architecture, database, API, security, testing, deployment-adjacent guides) |
| root | `README.md`, `STATUS.md`, `START_HERE.txt`, `start.bat`, `create-owner.bat`, `reset-password.bat`, `start-web.bat`, `alembic.ini`, `docker-compose.yml`, `.github/workflows/ci.yml` |
| `website/` | A Next.js copy that is **not** the running application and is not used by the install path |

Size: application Python ~1,756 lines, tests ~1,607 lines, served web assets ~240 KB.
No TODO or FIXME markers remain in `backend/app`.

## B. Architecture report

Layers, top to bottom:

1. **HTTP layer** - FastAPI routers under `backend/app/api/routes/`. Each route parses input with
   Pydantic models and returns a declared response model. No business logic lives in a route.
2. **Service layer** - `backend/app/modules/*/service.py`. Permission checks, tenant scoping and
   audit writes happen here, so a route cannot accidentally bypass them.
3. **Data layer** - SQLAlchemy 2.x models over SQLite by default. `DAHEMA_DATABASE_URL` also accepts
   `postgresql://` URLs; that path is not exercised by any test and is therefore **unverified**.
4. **Cross-cutting** - `core/config.py` (pydantic-settings, `DAHEMA_` prefix), `core/logging.py`
   (JSON lines), `core/request_id.py` (correlation id on every request and log line),
   `core/errors.py` (single error envelope: `{"error": {"code", "message", "request_id"}}`).
5. **Static UI** - `backend/app/web/`, mounted at `/`, `/login`, `/app`, `/assets`. Plain HTML, CSS
   and ES5-compatible JavaScript. No bundler, no build step, no framework runtime.
6. **Migrations** - Alembic. The application does not create tables itself at runtime.

Request path: request id middleware -> router -> dependency that resolves the bearer token to a
principal -> service (permission + tenant check, audit write) -> SQLAlchemy session -> response.

## C. Database schema report

Eleven tables in one migration (`bfeabdab24a7`):

| Table | Purpose | Notable columns |
| --- | --- | --- |
| `organizations` | Tenant root | unique `slug`, `status` |
| `branches` | Org structure | `organization_id` FK, unique code per org |
| `departments` | Org structure | `organization_id`, optional `branch_id` |
| `users` | People | unique `email`, `password_hash` (Argon2id), `is_superadmin` |
| `roles` | Roles per organisation | `slug`, `is_system` |
| `permissions` | Permission catalogue | unique `code`, `module` |
| `role_permissions` | Role to permission | composite key |
| `memberships` | User in organisation with role | unique (`organization_id`, `user_id`), `status` |
| `invitations` | Pending invitations | `token_hash`, `expires_at`, `accepted_at` |
| `sessions` | Login sessions | `token_hash` (SHA-256), `expires_at`, `revoked_at`, `ip_address`, `user_agent` |
| `audit_logs` | Append-only audit | `action`, `entity_type`, `entity_id`, `payload` (JSON), `actor_type` |

Tenant ownership is carried explicitly on every tenant-scoped row (`organization_id`). Isolation is
enforced in the service layer, not by row-level security policies, so the guarantee is application
level and is covered by tests that attempt cross-tenant reads.

## D. API endpoint inventory

Business endpoints (prefix `/api/v1`), data and analytics included:

| Method | Path | Purpose | Auth |
| --- | --- | --- | --- |
| GET | `/health` | Liveness probe | none |
| GET | `/health/ready` | Readiness probe, checks the database | none |
| GET | `/api/v1/meta` | Build metadata, database path, capability list | none |
| POST | `/api/v1/auth/login` | Exchange email and password for a session token | none (rate limiting absent) |
| POST | `/api/v1/auth/logout` | Revoke the current session | bearer |
| GET | `/api/v1/auth/me` | Principal, role and permissions for the token | bearer |
| GET | `/api/v1/audit` | Newest audit records for the caller's organisation | bearer + `audit.read` |
| POST | `/api/v1/data/datasets` | Upload a CSV or XLSX (or every worksheet of a workbook) | bearer + `data.import` |
| GET | `/api/v1/data/datasets` | Datasets in the caller's organisation | bearer + `data.import` |
| GET | `/api/v1/data/datasets/{id}` | One dataset with its column profile and issues | bearer + `data.import` |
| POST | `/api/v1/data/datasets/{id}/clean` | Drop duplicates, drop incomplete rows, fill missing values | bearer + `data.import` |
| POST | `/api/v1/data/datasets/{id}/columns` | Rename, drop or retype a column | bearer + `data.import` |
| POST | `/api/v1/data/datasets/{id}/mapping` | Map columns onto business roles | bearer + `data.import` |
| POST | `/api/v1/data/sheets` | List worksheets before importing | bearer + `data.import` |
| GET | `/api/v1/data/datasets/{id}/runs` | Import and cleaning history | bearer + `data.import` |
| GET | `/api/v1/data/datasets/{id}/dashboard` | Aggregates computed from the stored rows | bearer + `data.import` |
| GET | `/api/v1/data/datasets/{id}/analytics` | KPI catalogue, period filter, comparison | bearer + `data.import` |
| GET | `/api/v1/data/datasets/{id}/rows` | The rows behind a KPI, paginated | bearer + `data.import` |
| GET | `/api/v1/data/datasets/{id}/forecast` | Monthly forecast with model scores | bearer + `data.import` |
| POST/GET/DELETE | `/api/v1/data/views` | Saved dataset and period combinations | bearer + `data.import` |

Static and documentation routes: `GET /`, `GET /login`, `GET /app`, `GET /executive`, `GET /assets/*`,
`GET /docs` (Swagger UI with Authorize), `GET /redoc`, `GET /openapi.json`.
There is one non-HTTP entry point: the owner bootstrap script (`create-owner.bat` ->
`python -m app.cli create-owner`), plus the password reset command.

## E. Frontend assessment

- Served by FastAPI; there is no separate front end process and no Node dependency at runtime.
- Four pages: marketing home, login, application shell, executive dashboard.
- Bilingual with a genuine right-to-left layout for Arabic (logical CSS properties plus `dir`),
  English by default, choice stored in a cookie and in `localStorage`.
- The session token is kept in `sessionStorage` and mirrored into a cookie so a page refresh keeps
  the user signed in. That cookie is not `httpOnly`, which is a deliberate trade-off documented in
  `SECURITY_DESIGN.md`: the API is called with an `Authorization` header, not with the cookie.
- The application shell shows real state only. KPI cards read "No data" because the analytics module
  does not exist; the audit table is real data from the database.
- `website/` (Next.js) is dead weight. It is not built, not served, and not referenced by the install
  path. Decision: keep the folder with a README that says so; delete only on explicit request.

## F. Security assessment

Present and tested:

- Argon2id password hashing with per-password salts; no plaintext password is stored or logged.
- Session tokens are random, stored only as SHA-256 hashes, expire after 12 hours, support
  revoke-current and revoke-all, and record IP and user agent.
- Authorization is enforced in the service layer against named permissions (16 permissions,
  7 system roles seeded idempotently). A missing permission produces 403, not a filtered list.
- Tenant isolation is applied on every tenant-owned query; tests attempt cross-tenant reads.
- Audit trail is append-only: the writer refuses updates and deletes, and tests assert it.
- Errors never leak internals: one envelope, one code, one request id.
- Uploads do not exist yet, so no file is parsed. When they arrive, formulas will never be executed.

Gaps, stated plainly:

| Gap | Impact | Planned fix |
| --- | --- | --- |
| No rate limiting on login | Credential stuffing is slowed only by Argon2id cost | Token bucket per IP and per account before Module 02 ships publicly |
| Session cookie is not `httpOnly` | XSS could read the token | Move to an `httpOnly` cookie plus CSRF token when the UI stops using bearer headers |
| No CSRF protection | Not exploitable while auth is a bearer header | Same change as above |
| No HTTPS enforcement | Local use only | Reverse proxy or `--forwarded-allow-ips` guidance before any public deployment |
| No dependency lock file | Reproducibility depends on version pins | Generate a lock file in CI |
| No pagination on the audit list | Large organisations would get a big response | Cursor pagination in Module 02 |

## G. Existing test results

Command: `.venv/bin/python -m pytest backend/tests` (Python 3.10).
Result at this commit: all test modules pass with no failures and no errors. The suite covers health
and readiness, configuration validation, the error envelope, request ids, password hashing,
authentication service, login/logout/me endpoints, permission enforcement, tenant isolation, schema
constraints, role seeding, migrations, the append-only audit trail, the two-organisation exit test,
and the served web pages.

Note on the environment: running the whole suite in one command exceeds the two-minute command limit
of this build environment, so it was run in per-file groups; every group was green.

## H. Technical debt

1. Rate limiting is absent on authentication endpoints.
2. The audit list has no pagination.
3. The token cookie is not `httpOnly` (documented trade-off, still debt).
4. `docs/` has drifted from the code in several places; several documents describe the plan, not the
   build. This audit is the reference until each document is corrected.
5. `website/` is an unbuilt Next.js copy and must be either deleted or clearly labelled (labelled now).
6. No dependency lock file and no coverage measurement in CI.
7. No background worker, so long jobs (profiling, forecasting) will need one in Module 02.
8. SQLite is a single-writer database; concurrent imports will need a queue or a PostgreSQL move
   later. The decision to stay on SQLite is recorded in `README.md` and `SYSTEM_ARCHITECTURE.md`.

## I. Implemented versus planned

| Capability | State |
| --- | --- |
| Configuration, logging, request ids, error envelope | Implemented and tested |
| Health and readiness probes | Implemented and tested |
| Identity: users, Argon2id, sessions, revocation | Implemented and tested |
| Tenancy: organisations, branches, departments, memberships | Implemented and tested |
| Roles and permissions (16 permissions, 7 roles) | Implemented and tested |
| Append-only audit trail | Implemented and tested |
| Owner bootstrap and password reset | Implemented and tested |
| Served web UI, English and Arabic RTL | Implemented and inspected in a browser |
| Data management: upload, profiling, quality score, cleaning, column operations, mapping, multi-sheet import, history | Implemented and tested |
| Analytics: KPI catalogue with definitions and formulas, period filter, comparison, drill-down, saved views, executive page | Implemented and tested |
| Forecasting: naive, seasonal naive and linear trend, scored on a holdout window | Implemented and tested on synthetic series; **not validated on a real company history** |
| Optimisation, decision management | **Not built** |
| Reporting and exports | **Not built** |
| Invitations acceptance flow | Schema exists, endpoint **not built** |
| Rate limiting, `httpOnly` cookies with CSRF, dependency lock file | **Not built** (debt, listed in section H) |

## J. Prioritized roadmap

1. **Module 02 - Data management.** Excel and CSV upload with drag and drop, file and type
   validation, column detection, preview, profiling (missing values, duplicates, type checks),
   cleaning actions, import history, data-quality score and an error report. Target shape of the data:
   sales and inventory. Uploaded formulas are never executed; workbooks are read as data only.
2. **Executive dashboard.** Real KPIs and charts computed from imported sales and inventory data,
   with the formula of each KPI published next to it.
3. **Analytics module.** Period comparison, drill-down, saved views.
4. **Forecasting.** Demand models scored on a holdout window against a naive baseline.
5. **Optimisation.** Linear and mixed-integer models reporting feasibility and solver status.
6. **Decisions and reports.** Recommendation records with objective, constraints, alternatives,
   approval by a named user, and expected versus actual outcome.
7. Cross-cutting before any public exposure: rate limiting, `httpOnly` cookies with CSRF, cursor
   pagination, dependency lock file, coverage gate in CI.
