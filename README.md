# DA.HEMA Intelligence

**Decision intelligence that runs on your own machine.** Import operational data, see every figure next to the formula it came from, forecast with a measured error, plan purchases under real constraints, and record decisions that a named person approves.

Live demo: <https://dahema-intelligence-production.up.railway.app/>

![The Executive dashboard, signed in as the organisation owner](docs/screenshots/executive-dashboard.png)

*The Executive dashboard on the live demo, signed in as the owner of an organisation with four imported datasets. Each card shows its definition, its formula and the columns it was computed from.*

## Who it is for

Small operations and retail teams that make daily decisions out of spreadsheets: what to reorder, how much, which numbers to trust, and who signed off on it. It is built to be run by one or two people, with no data team, no paid API and no external model endpoint.

The rule through the whole product is that a number nobody measured says so. A figure that cannot be computed reads "Not available" rather than zero, a forecast carries the error it was scored on, and an optimiser reports the constraint that bound it.

## What ships today

### Data

- Import CSV, XLSX and JSON files (up to 25 MB and 200,000 rows) and see a quality report before anything is analysed: rows, columns, missing cells, duplicate rows, the type detected for each column, and a plain-language list of problems.
- Clean inside the app: fill missing values with a constant, the mean or the most common value; rename or drop a column; correct a wrongly detected type; remove duplicate or incomplete rows. Every action is kept in the import history.
- Map columns to what they mean (date, revenue, units, stock on hand, reorder level, cost, item, region). Analytics, forecasts and the purchase plan read that mapping.
- Attach a PostgreSQL or MySQL database as a data source and sync it on a schedule.

### Numbers

- Analytics: a query builder that groups a dataset by a column, aggregates another, filters, and draws bars, pie, stacked share, heatmap, area or scatter. Queries can be saved. Every result says how many rows it read and how many it matched.
- Executive dashboard: KPI cards, each with its definition, formula and the columns behind it, with period comparison and saved views.
- User-defined KPIs with versions, so a changed definition does not silently rewrite history.

### Planning

- Forecasting: up to five models are fitted and scored on months they never saw during fitting. The model with the lowest measured error wins, its error is printed beside the forecast, and the result comes with a low and high value. With too little history there is no forecast and the page says so.
- Reorder point and safety stock with the arithmetic shown on screen.
- Two sets of assumptions can be saved and compared; both are recomputed at comparison time, so neither side is a stale number.

### Decisions

- Purchase plan optimiser: maximises gross margin on the units bought, subject to a budget and a storage limit, with each item capped by its shortfall against expected demand. It reports the solver status, the objective value, the planned spend and which constraint stopped the plan.
- Decision records move through detect, propose, assign, approve, execute and revise. Once decided, a decision cannot be changed. Only roles with approval rights can approve, and no API key can.
- Order preparation copies the approved lines into the system and transmits nothing until a separate confirmation.

### Reporting

- Reports freeze their figures at the moment they are generated, so a report read today still shows what it showed then.
- Download as CSV, XLSX (summary, KPIs, forecast) or PDF with the definitions and formulas included.
- Scheduled delivery sends the stored report rather than a fresh query.

### Access and record keeping

- Sign-up, sign-in, 12-hour server-side sessions, password reset, invitations and seven roles, all enforced on the server.
- Every tenant-owned row carries its organisation, and cross-tenant reads are covered by tests that attempt them.
- An append-only audit trail records sign-ins, changes and refused actions, and refuses updates and deletes.
- API keys are shown once, scoped and revocable; webhooks are signed with a per-webhook secret in an `X-DAHEMA-Signature` header.
- The interface is English and Arabic with a real right-to-left layout. Language, timezone, date format and currency label are per user.

## What is not built yet

- Branches and departments screens. The tables exist and are migrated; there is
  no screen for them, and no route.
- A third-party security audit.
- A multi-worker deployment. One process serves the API and the pages.
- Billing. The plans on the site are described as planned, and nothing on it can be bought.
- External models or AI endpoints. Every forecast and plan is fitted in-process on your own data.
- Email sending without configuration. Set `DAHEMA_EMAIL_PROVIDER` with the matching credentials
  (`smtp`, `resend` or `brevo`) to send; without them the app prepares a ready-to-send `.eml` file
  instead and the password-reset page says so.
- A share link for a report. Delivery is by mail, or by the `.eml` file.
- Two-factor authentication, and a penetration test by someone outside this
  repository.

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

The suite is in `backend/tests`: 785 test functions. `.github/workflows/ci.yml`
runs it on every push and pull request across Python 3.10, 3.11 and 3.12, and
adds four more jobs:

| Job | What it proves |
| --- | --- |
| `clean-install` | the app installs from `requirements.txt` alone, migrates an empty database and starts |
| `lock-file` | `requirements.lock` is a complete install set and nothing in `requirements.txt` is missing from it |
| `coverage` | the suite under `pytest-cov`; the total is printed in the job summary and quoted below |
| `postgres` | the live tests in `backend/tests/test_postgres_live.py` run against a real `postgres:16` server |

**Coverage: 91% of `backend/app`** - 8,455 statements, 776 missed - measured by
the `coverage` job on 2026-12-30, commit `71ab47d` (`pytest-cov`,
`--cov=backend/app`; the same run reported 847 tests passed and 9 skipped in
6m55s). The figure is quoted from that job rather than typed by hand; run
`python -m pytest --cov=backend/app` to see the current one.

The PostgreSQL tests skip themselves unless `DAHEMA_TEST_POSTGRES_URL` is set, so
a local `pytest` run does not need a database server. `docs/POSTGRES.md` says how
to run them.

## Deploy

The repository ships a `Dockerfile` and `scripts/container_start.sh`; migrations run before the process answers. `railway.json` is the Railway configuration, and `docs/DEPLOY_RAILWAY.md` walks through that deployment. Set `DAHEMA_DATABASE_URL` to a PostgreSQL URL on any host that redeploys, or the database file goes with the old container.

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
| [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) | Workflow, standards and commit style |

## Licence

No licence file is included in this repository yet.
