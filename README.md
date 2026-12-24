# DA.HEMA Intelligence

**Decision Intelligence Operating System** - turn business data into smarter decisions.

Zero budget. Open source. Local-first. One command to run.

> **Status: Phase 0 delivered, Phase 1 groundwork in place.** The API skeleton,
> health probes, configuration, logging and error handling exist and are tested.
> The identity, tenancy and audit schema exists and is created by a real
> migration, and login, logout, session revocation and permission enforcement
> work end to end, with 110 tests passing. The business modules and the website
> do **not** exist yet.
> [docs/PHASE_0_REPORT.md](docs/PHASE_0_REPORT.md) is the exact record of what
> was run for Phase 0.

## What it will be

A platform that turns operational data into decisions: forecasts with measured
accuracy, optimisation results with a real solver status, recommendations with
their data, assumptions and expected financial impact, and approvals recorded
against a named person, then compared with what actually happened.

## Quick start

```bash
git clone https://github.com/almdawyabrahym0-pixel/DA.HEMA-INTELLIGENCE.git
cd DA.HEMA-INTELLIGENCE
python3 -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scripts/create_owner.py     # create your own organisation and owner account
python -m alembic upgrade head     # create the identity and audit schema
python scripts/seed_reference_data.py
python -m pytest -v                # 110 tests
python -m uvicorn app.main:app --app-dir backend --reload --port 8000
```

Then open <http://127.0.0.1:8000/>. Windows instructions, PostgreSQL and
troubleshooting: [docs/INSTALLATION_GUIDE.md](docs/INSTALLATION_GUIDE.md).

## Endpoints in this phase

| Route | Purpose |
| --- | --- |
| `GET /` | The public site (HTML) |
| `GET /api/v1/identity` | Service identity (JSON) |
| `GET /health` | Liveness (does not touch the database) |
| `GET /health/ready` | Readiness (real database round trip, 503 when it fails) |
| `GET /api/v1/meta` | Implemented and planned capabilities |
| `POST /api/v1/auth/login` | Exchange email and password for a session token |
| `POST /api/v1/auth/logout` | Revoke the current session |
| `GET /api/v1/auth/me` | Who the token belongs to |
| `GET /api/v1/audit` | Audit trail for the caller's organisation (needs `audit.read`) |
| `GET /docs` | Interactive API documentation |

## Your own account

Double-click `create-owner.bat` (Windows) or run `python scripts/create_owner.py`.
It asks for an email, a name, an organisation and a password typed twice without
echo. The password is hashed with Argon2id and never written to a file. Running
it again with the same email changes nothing. Forgot the password? Double-click
`reset-password.bat`: it asks for the email and a new password, changes it and
signs out every open session.

## Website

The site is served by the API itself, so there is nothing to install:

| Address | What it is |
| --- | --- |
| `http://127.0.0.1:8000/` | Public site: hero, problem, platform engines, industry packs, how we build |
| `http://127.0.0.1:8000/login` | Sign-in screen, posting to the real `/api/v1/auth/login` |
| `http://127.0.0.1:8000/app` | Application shell: sidebar, header, KPI placeholders, live audit trail |
| `http://127.0.0.1:8000/docs` | API documentation |

Plain HTML, CSS and JavaScript under `backend/app/web/`, no build step and no
Node.js needed. English is the default; the button in the header switches to
Arabic and flips the whole layout to RTL. The token is kept in sessionStorage
and mirrored to a cookie so a refresh does not sign you out.

`website/` still holds the Next.js version written earlier. It is **not** used
by the running app and has never been built; the FastAPI-served site above is
the one that runs.

## Structure

```
backend/app/        FastAPI application
  core/             configuration, logging, request ids, error handling
  db/               engine factory, session factory, base classes, health probe
  api/routes/       HTTP routes
  modules/identity/ organizations, users, roles, tenancy, passwords, seeding
  modules/audit/    append-only audit trail
backend/tests/      pytest suite (110 tests)
migrations/         Alembic environment and revisions
docs/               charter, architecture, database, modules, API, security,
                    roadmap, testing, installation, user guide, contributing
infrastructure/     Docker files (written, not executed)
scripts/            run_dev.sh, run_dev.ps1, smoke_test.py
backend/app/web/    the site the API serves: HTML, CSS, JS, no build step
website/            earlier Next.js version, unused and unbuilt
sample_data/        demo datasets (added in Phase 2)
```

## Documentation

| Document | Contents |
| --- | --- |
| [PROJECT_CHARTER.md](docs/PROJECT_CHARTER.md) | Purpose, scope, constraints, definition of done |
| [SYSTEM_ARCHITECTURE.md](docs/SYSTEM_ARCHITECTURE.md) | Layers, boundaries, technology decisions |
| [DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) | Tenancy model, planned entities, conventions |
| [MODULE_SPECIFICATIONS.md](docs/MODULE_SPECIFICATIONS.md) | Ten modules with acceptance criteria and status |
| [API_SPECIFICATION.md](docs/API_SPECIFICATION.md) | Conventions and current routes |
| [SECURITY_DESIGN.md](docs/SECURITY_DESIGN.md) | Threat model and what is not yet protected |
| [DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md) | Phases 0-8 with exit criteria |
| [TESTING_STRATEGY.md](docs/TESTING_STRATEGY.md) | What is tested now, what each phase must add |
| [INSTALLATION_GUIDE.md](docs/INSTALLATION_GUIDE.md) | Windows PowerShell and Linux setup |
| [USER_GUIDE.md](docs/USER_GUIDE.md) | What the product does and does not do yet |
| [CONTRIBUTING.md](docs/CONTRIBUTING.md) | Workflow, standards, commit style |
| [CHANGELOG.md](docs/CHANGELOG.md) | Version history |
| [PHASE_0_REPORT.md](docs/PHASE_0_REPORT.md) | Verified evidence for this phase |

## What works today

- Sign in with your own account and organisation, with roles, permissions and an append-only audit
  trail.
- Upload a CSV or Excel file (drag and drop, one worksheet or every worksheet), read a real quality
  report, clean it (drop duplicates, drop incomplete rows, fill missing values), rename, drop or
  retype columns, and map columns onto business roles.
- See KPIs where every figure carries its definition, formula, columns and source, filter by period,
  compare with the previous period, drill down to the rows behind a number, and save views.
- Read a monthly forecast with every model scored on a holdout window, and a plain statement that a
  forecast is a projection with an error.
- An executive dashboard at `/executive` and full English and Arabic, the Arabic being a real
  right-to-left layout.

Not built yet: optimisation, decision management, reporting and exports, invitations, rate limiting.
`docs/REPOSITORY_AUDIT.md` lists every capability with its state.

## Database decision (settled)

The project runs on SQLite. It needs no server, no install and no account, which is what the
zero-budget constraint requires. PostgreSQL is supported by configuration for a future migration
only: no PostgreSQL deployment exists, none is planned for the current phase, and the migration path
is described in `docs/SYSTEM_ARCHITECTURE.md`. Do not move to PostgreSQL before there is a real
concurrency or size reason and a migration plan with tests.

The current state of the code, including what is built and what is not, is recorded in
`docs/REPOSITORY_AUDIT.md`.

## Constraints this project runs under

- **No money.** Every dependency is free and open source; every model runs locally.
- **No invented results.** A forecast states its holdout accuracy; an optimiser states its solver status; a recommendation carries its evidence.
- **No unverified claims.** Documentation marks each part Planned, In development, Implemented, Tested or Production ready.

## Licence

Not yet chosen. Until one is added, all rights are reserved by the author.

Session handling and CSRF protection: [docs/SECURITY.md](docs/SECURITY.md).

Invitations: [docs/INVITATIONS.md](docs/INVITATIONS.md).

Optimisation: [docs/OPTIMIZATION.md](docs/OPTIMIZATION.md).

Decision records: [docs/DECISIONS.md](docs/DECISIONS.md).

User guides (owner): [English](docs/USER_GUIDE_EN.md) · [بالعربي المصري](docs/USER_GUIDE_AR.md).

Customer guides: [English](docs/CUSTOMER_GUIDE_EN.md) · [بالعربي المصري](docs/CUSTOMER_GUIDE_AR.md).

Deployment on Railway: [English](docs/DEPLOY_RAILWAY.md) · [بالعربي](docs/DEPLOY_RAILWAY_AR.md).
