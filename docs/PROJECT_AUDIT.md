# Project audit — baseline before Phase 1

Recorded on 2026-12-25, against commit `5abeff9`, before any Phase 1 change. Every number here was produced by running the code in this repository, not estimated.

## Stack, as installed

| Piece | Version | Source |
| --- | --- | --- |
| Python | 3.10 locally, 3.12 in the container image | requirements.txt |
| FastAPI | 0.162.5 | requirements.txt |
| uvicorn | 0.54.0 | requirements.txt |
| Pydantic | 2.14.4 | requirements.txt |
| pydantic-settings | 2.15.0 | requirements.txt |
| SQLAlchemy | 2.0.59 | requirements.txt |
| Alembic | 1.20.1 | requirements.txt |
| argon2-cffi | 25.1.0 | requirements.txt |
| openpyxl | 3.1.5 | requirements.txt |
| python-multipart | 0.0.20 | requirements.txt |
| pytest | 9.2.0 | requirements.txt |
| httpx | 0.29.0 | requirements.txt |

No paid dependency, no third-party API, no build step. The web interface is plain HTML, CSS and JavaScript served by the same process as the API.

## Size, measured

| Measure | Value |
| --- | --- |
| Python files under backend/app | 59 |
| Lines of Python under backend/app | 7698 |
| HTTP routes (OpenAPI) | 47 |
| Database tables | 19 |
| Migrations | 9 |
| Web pages | 8 (index, login, app, executive, reports, decisions, invite, setup) |
| Permissions | 16 |
| System roles | 7 |
| Git commits | 50 |
| Tests | 281 collected, 281 passed (run on 2026-12-25, exit 0) |

## What is verified working

Each item below is backed by tests, and the browser-driven parts were also driven in Chrome and inspected.

- Sign-in with Argon2id hashing, server-side sessions that can be revoked, rate limiting of failed attempts, and CSRF protection on every state-changing request that rides on the session cookie.
- Multi-tenant isolation: every service query is scoped by organisation, with tests that read, write and export across two organisations and expect 404.
- Append-only audit trail covering authentication, imports, cleaning, mapping, exports, reports, decisions and invitations.
- CSV and XLSX import, including every worksheet of a workbook in one action, with type detection, missing cells, duplicates and a quality score.
- Cleaning: remove duplicates, remove incomplete rows, fill with a constant, the column mean or the most common value, with a recorded cleaning run.
- Column operations: rename, drop and retype; manual mapping of columns onto business roles.
- Analytics: a KPI catalogue where each figure carries its definition, formula and the columns it used; period filter; previous-period comparison; margin KPIs; drill-down to the rows; saved views; an executive page.
- Forecasting: naive, seasonal naive and linear trend, each scored on a holdout window, the winner chosen by measured error, a stated range, and an explicit statement that a forecast is a projection.
- Optimisation: a linear programme solved by a simplex written in this repository, with budget and storage constraints, binding constraints, sensitivity and a solver status.
- Decision records: proposal, approval and rejection, decided once, with the evidence frozen at proposal time.
- Reports: frozen snapshots downloadable as CSV, XLSX and a PDF written by this repository's own PDF writer, plus a ready-to-send .eml file.
- Email delivery behind configuration: SMTP locally, an HTTPS email API for hosts that block SMTP, and a plain refusal with the .eml fallback when neither is configured.
- Deployment: a Docker image, a single start script that migrates before serving and stops on failure, zero-configuration defaults on a mounted volume, and a first-run setup page that replaces the terminal script on a host.

## Known gaps, named honestly

These are the items the master prompt asks for that this build does not have. None of them is pretended to work in the interface.

- Data source connectors beyond files: no SQL Server, PostgreSQL, MySQL, SQLite or REST API ingestion. The module exists for files only.
- Data Quality Center as its own module: quality is computed at import time; there is no separate centre with correction approval workflow and quality trends over time.
- Analytics Studio query builder: the KPI layer is fixed, not a user-built query builder, and there is no SQL console.
- KPI management as data: figures are computed from column roles; users cannot yet define their own KPI with a target, owner and threshold, nor keep versions of a definition.
- Alerts and notifications: not built at all. No threshold alerts, no in-app notification centre.
- Scheduled reporting and scheduled synchronisation: not built.
- Organization management beyond memberships: no branches or departments UI, although the tables exist.
- API and integrations surface: OpenAPI is published, but there are no API keys, no webhooks and no integration connectors.
- PostgreSQL: supported by configuration and by the migrations, but production still runs SQLite on a volume; no PostgreSQL deployment has been exercised.
- Testing depth: 281 tests, but no browser automation in CI, no load testing, and no penetration test.

## Method used for this baseline

1. Read the repository: routes, services, models, migrations, pages and configuration.
2. Ran the full suite and recorded the result.
3. Inspected the OpenAPI document generated by the running app for the route inventory.
4. Read the SQLAlchemy metadata for the table inventory.
5. Started the application against an empty database, created an owner through the first-run page, and exercised the flows in a browser.
6. Recorded what is missing as missing, in this document, rather than as planned work that sounds done.

