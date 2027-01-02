# DA.HEMA Intelligence

**Decision intelligence you run yourself.** Import the sales, stock and purchasing files you already keep. Every figure comes with the formula that produced it, forecasts carry the error they were scored on, purchase plans report the constraint that stopped them, and a decision is only final when a named person approves it.

**Live demo:** <https://dahema-intelligence-production.up.railway.app/>

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](#stack)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.162-009688?logo=fastapi&logoColor=white)](#stack)
[![Tests](https://img.shields.io/badge/tests-785%20functions-brightgreen)](#tests)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue)](LICENSE)

![The Executive dashboard on the live demo](docs/screenshots/executive-dashboard.png)

*The Executive dashboard on the live demo, signed in as the owner of an organisation with 3,840 imported rows. Each card carries its definition, its formula and the columns it was computed from, so the number can be checked instead of trusted.*

## Who it is for

Small operations and retail teams that make daily decisions out of spreadsheets: what to reorder, how much, which number is right, and who signed off on it. It runs on one machine, for one or two people, with no data team, no paid API and no external model endpoint.

One rule runs through the whole product: **a number nobody measured says so.** A figure that cannot be computed prints "Not available" rather than zero, a forecast states the error it was scored on, an optimiser names the constraint that bound it, and a report keeps the figures it had the day it was generated.

## A tour of the app

Every screenshot below is the live demo, taken from a real signed-in account with an imported dataset. Nothing is mocked up.

### Analytics: group, aggregate, and keep the evidence

![Analytics query result](docs/screenshots/analytics.png)

*A query builder that groups by any real column, aggregates another, and draws bars, pie, stacked share, heatmap, area or scatter. Every result reports how many rows it read and how many it matched: 3,840 read, 3,840 matched, 4 groups. Queries can be saved, and a KPI is the same query plus a target.*

### Planning: a forecast with its error, and the arithmetic on the page

![Forecast model comparison and forecast range](docs/screenshots/planning-forecast.png)

*Five models are fitted and scored on months they never saw during fitting. The winner is chosen by measured error, its MAE and percentage error are printed beside it, and the projection comes with a low and a high value. Reorder point and safety stock are computed from the same data, with the formula written above the result.*

### Decisions: the plan, the constraint, and the person who approves it

![Purchase plan result with solver status and binding constraint](docs/screenshots/decisions-purchase-plan.png)

*A linear programme maximises gross margin on the units bought, subject to a budget and a storage limit, with each item capped by its shortfall against expected demand. The result reports the solver status, the objective, the planned margin and spend, and which constraint stopped the plan, plus what ten percent more budget or storage would buy. Nothing is ordered until a person with approval rights accepts it.*

### Data quality: measured by the run that imported the file

![Data quality score and import history](docs/screenshots/data-quality.png)

*Every score comes from an import run and is kept with it: rows accepted, rows rejected, the issues found, and the history of the last ten runs. A correction is measured, sent to Decisions with its exact effect, and applied only when someone approves it. A dataset that was never run shows no score, not zero.*

### Reports: frozen, downloadable, and safe to send

![Saved reports with CSV, XLSX and PDF downloads](docs/screenshots/reports.png)

*A report freezes the KPIs, the period comparison, the quality summary and the forecast at the moment it is generated, then downloads as CSV, XLSX (summary, KPIs, forecast) or PDF with the definitions included. Scheduled delivery sends the stored report, not a fresh query, so the figures cannot drift between the person who read it and the person who receives it.*

## What is in it

### Data in

- Import CSV, XLSX and JSON files up to 25 MB and 200,000 rows, single sheet or whole workbook, and see a quality report first: rows, columns, missing cells, duplicate rows, the type detected for each column, and a plain-language list of problems.
- Clean inside the app: fill missing values with a constant, the mean or the most common value; rename, drop or retype a column; remove duplicate or incomplete rows. Every action stays in the import history.
- Map columns onto what they mean (date, revenue, units, stock on hand, reorder level, cost, item, region). Analytics, forecasts and the purchase plan read that mapping.
- Attach a PostgreSQL or MySQL database as a data source, read a table or a single SELECT into a dataset, and sync it on a schedule. The connector refuses to write and the password is stored encrypted.

### Numbers

- A query builder with group by, aggregation, filters and six chart types, saved queries, and drill-down to the rows behind a figure.
- KPI cards with a definition, a formula and the columns used, period comparison and saved views.
- User-defined KPIs with versions, so a changed definition cannot silently rewrite history.
- Alerts that read the KPI's own warning and critical levels, so an alert never disagrees with the number on the analytics page.

### Planning

- Forecasting across five models (last value repeated, same month last year, linear trend, exponential smoothing with level and trend, straight line plus month of year), scored on a holdout window, with MAE and percentage error shown and a low to high range. With too little history there is no forecast and the page says so.
- Reorder point and safety stock with the arithmetic on screen.
- Two sets of assumptions saved and compared, both recomputed at comparison time so neither side is a stale number.

### Decisions

- A purchase plan optimiser over budget and storage limits, reporting solver status, objective, planned spend, the binding constraint and a sensitivity line.
- Decision records that move through detect, propose, assign, approve, execute and revise. Once decided, a decision cannot be changed. Only roles with approval rights can approve, and no API key can.
- Detection that proposes and never approves: an item under its reorder point or a dataset with duplicate rows becomes a proposal, and running detection twice does not duplicate the list.
- Order preparation copies approved lines into the system and transmits nothing until a separate confirmation.

### Reporting and record keeping

- Frozen reports as CSV, XLSX or PDF, with scheduled delivery and every attempt kept.
- An append-only audit trail that records sign-ins, changes and refused actions, and refuses updates and deletes.
- API keys shown once, scoped and revocable; webhooks signed with a per-webhook secret in an `X-DAHEMA-Signature` header.
- Sign-up, sign-in, server-side sessions, password reset, invitations and seven roles, all enforced on the server. Every tenant-owned row carries its organisation, and cross-tenant reads are covered by tests that attempt them.
- English and Arabic with a real right-to-left layout. Language, timezone, date format and currency label are per user.

## Stack

- Python 3.10+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic migrations.
- SQLite by default for a local install; PostgreSQL for a server (psycopg2). PostgreSQL and MySQL can also be read as external data sources (psycopg2, PyMySQL).
- Argon2id password hashing and server-side sessions.
- The interface is plain HTML, CSS and JavaScript served by the same FastAPI process. No Node.js and no build step.
- `openpyxl` reads and writes Excel. Reports and PDFs are written by this project's own code, so no report or PDF library is needed.
- pytest for the test suite; GitHub Actions runs it on Python 3.10, 3.11 and 3.12.
- `website/` holds an earlier Next.js version of the marketing page. It is not used by the running app and has never been built.

## Run it locally

```bash
git clone https://github.com/almdawyabrahym0-pixel/DA.HEMA-INTELLIGENCE.git
cd DA.HEMA-INTELLIGENCE

python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m alembic upgrade head            # create the schema
python scripts/seed_reference_data.py     # roles and permissions
python scripts/create_owner.py            # your organisation and owner account

python -m uvicorn app.main:app --app-dir backend --reload --port 8000
```

Open <http://127.0.0.1:8000> and sign in. The API documentation is at <http://127.0.0.1:8000/docs>.

The order matters: `create_owner.py` needs the roles that `seed_reference_data.py` creates, so the seed script runs first. `create_owner.py` asks for an email, your name, an organisation and a password typed twice without echo; the password is hashed with Argon2id and never written to a file. Forgotten password: `python scripts/create_owner.py --reset-password`, or `reset-password.bat` on Windows.

On Windows, `start.bat` does the first four steps for you and starts the server; `create-owner.bat` creates the owner account.

## Configure the database

Every setting uses the `DAHEMA_` prefix. Copy `.env.example` to `.env` and change what you need; every setting has a working default for a local install.

**SQLite (default).** Nothing to configure: the database is `dahema_dev.db` in the project folder.

**PostgreSQL.** Point the app at a server and run the migrations:

```bash
# .env
DAHEMA_DATABASE_URL=postgresql://user:password@host:5432/dahema

python -m alembic upgrade head
```

`docs/POSTGRES.md` lists what has been verified against PostgreSQL and what still needs a live server. `scripts/postgres-schema.sh` prints the full DDL in offline mode.

**Backups.** `python scripts/backup.py save --database ./dahema_dev.db --to ./backup.db` copies a SQLite database consistently while the app is running, and verifies the copy. For PostgreSQL use `pg_dump`. Both are described in `docs/BACKUP.md`.

**In a container.** The app keeps its database and uploads under `/data`, so mount a volume there. The start script stops rather than serve a database that has no schema, and warns when the database would be lost on the next deploy.

## Tests

```bash
python -m pytest -v
```

The suite is in `backend/tests`: 785 test functions. `.github/workflows/ci.yml` runs it on every push and pull request across Python 3.10, 3.11 and 3.12, and adds four more jobs:

| Job | What it proves |
| --- | --- |
| `clean-install` | the app installs from `requirements.txt` alone, migrates an empty database and starts |
| `lock-file` | `requirements.lock` is a complete install set and nothing in `requirements.txt` is missing from it |
| `coverage` | the suite under `pytest-cov`; the total is printed in the job summary and quoted below |
| `postgres` | the live tests in `backend/tests/test_postgres_live.py` run against a real `postgres:16` server |

**Coverage: 91% of `backend/app`**, 8,455 statements with 776 missed, measured by the `coverage` job on 2026-12-30, commit `71ab47d` (the same run reported 847 tests passed and 9 skipped in 6m55s). The figure is quoted from that job rather than typed by hand; run `python -m pytest --cov=backend/app` to see the current one.

The PostgreSQL tests skip themselves unless `DAHEMA_TEST_POSTGRES_URL` is set, so a local `pytest` run does not need a database server. `docs/POSTGRES.md` says how to run them.

## Deploy

The repository ships a `Dockerfile` and `scripts/container_start.sh`; migrations run before the process answers. `railway.json` is the Railway configuration, and `docs/DEPLOY_RAILWAY.md` walks through that deployment. Set `DAHEMA_DATABASE_URL` to a PostgreSQL URL on any host that redeploys, or the database file goes with the old container.

## What is not built yet

Said plainly, because a product page that hides its gaps is the thing this project exists to avoid:

- Branches and departments screens. The tables exist and are migrated; there is no screen for them and no route.
- A third-party security audit, and a penetration test by someone outside this repository.
- A multi-worker deployment. One process serves the API and the pages.
- Billing. The plans on the site are described as planned, and nothing on it can be bought.
- External models or AI endpoints. Every forecast and plan is fitted in-process on your own data.
- Email sending without configuration. Set `DAHEMA_EMAIL_PROVIDER` with the matching credentials (`smtp`, `resend` or `brevo`) to send; without them the app prepares a ready-to-send `.eml` file instead, and the password-reset page says so.
- A share link for a report. Delivery is by mail, or by the `.eml` file.
- Two-factor authentication.
- A SQL console, and a REST ingestion connector.

`docs/FEATURE_MATRIX.md` lists all fifteen modules against the code, with the file, route or test that proves each line.

## Documentation

| Document | Contents |
| --- | --- |
| [docs/INSTALLATION_GUIDE.md](docs/INSTALLATION_GUIDE.md) | Windows and Linux setup, PostgreSQL, troubleshooting |
| [docs/CUSTOMER_GUIDE_EN.md](docs/CUSTOMER_GUIDE_EN.md) | Using the product, step by step (Arabic: `docs/CUSTOMER_GUIDE_AR.md`) |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Layers, boundaries and technology decisions |
| [docs/API_SPECIFICATION.md](docs/API_SPECIFICATION.md) | Conventions and routes |
| [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) | Tenancy model and table conventions |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Decision records, approvals and order preparation |
| [docs/FORECASTING.md](docs/FORECASTING.md) | Models, scoring and prediction intervals |
| [docs/SECURITY.md](docs/SECURITY.md) | What is protected and what is not yet |
| [docs/FEATURE_MATRIX.md](docs/FEATURE_MATRIX.md) | Every module against the code that implements it |
| [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) | Workflow, standards and commit style |

## Licence

MIT. See [LICENSE](LICENSE).
