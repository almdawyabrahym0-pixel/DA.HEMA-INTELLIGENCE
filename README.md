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
| `GET /` | Service identity |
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

`website/` holds the Next.js application: the public site, the sign-in screen and
the application shell, English by default with a real Arabic RTL layout.
Windows: double-click `start-web.bat` after `start.bat` is running. It expects
the API on `127.0.0.1:8000` and serves the site on `127.0.0.1:3000`.

**Status of the website: source written, not yet installed or built here.** The
packages could not finish installing in the build environment, so the build and
the rendered pages are unverified. Do not treat it as working until it builds.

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
website/            Next.js site and application shell (unverified build)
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

## Constraints this project runs under

- **No money.** Every dependency is free and open source; every model runs locally.
- **No invented results.** A forecast states its holdout accuracy; an optimiser states its solver status; a recommendation carries its evidence.
- **No unverified claims.** Documentation marks each part Planned, In development, Implemented, Tested or Production ready.

## Licence

Not yet chosen. Until one is added, all rights are reserved by the author.
