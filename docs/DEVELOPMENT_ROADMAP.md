# Development Roadmap - DA.HEMA Intelligence

One phase at a time. A phase closes only when its milestone runs and its tests
pass. Status as of Phase 0 delivery.

| Phase | Milestone | Exit criteria | Status |
| --- | --- | --- | --- |
| 0 | Foundation | Repository, documentation set, FastAPI service with health probes, automated tests passing, installation guide, git history | **Delivered** (see [PHASE_0_REPORT.md](PHASE_0_REPORT.md)) |
| 1 | Identity, tenancy, database | Schema and migrations, organisations, users, roles, login, sessions, RBAC, tenant isolation with tests, website shell | **In development**: schema, migrations, tenant scoping, audit trail, password hashing and role seeding are done and tested; login, sessions and RBAC enforcement are next |
| 2 | Data management | CSV/Excel import with a rejection report, datasets, profiling, quality report, PostgreSQL source connection | Planned |
| 3 | Business intelligence | KPI definitions, executive and operational dashboards, period comparison, drill-down, export | Planned |
| 4 | Demand and inventory | Forecasting with holdout evaluation against a naive baseline, inventory policy, replenishment proposals | Planned |
| 5 | Procurement, production, finance | Supplier performance, purchase planning, production scheduling with capacity checks, margin and cash views | Planned |
| 6 | Optimisation and simulation | Reusable solver interfaces, LP/MIP/CP models, scenario simulation, solver status reporting, tests for infeasible and unbounded cases | Planned |
| 7 | Decision management | Recommendations with full evidence, approvals with recorded approver, outcome tracking against expected impact, audit trail | Planned |
| 8 | Hardening and release | Security review, backup and restore, monitoring, performance pass, deployment guide, production checklist | Planned |

## Phase 0 detail (delivered)

1. Environment inspection: Python 3.10.12, Node 22.24.0, git 2.34.1, pip available, no Docker, no PostgreSQL server.
2. Project structure created, with only meaningful modules.
3. Documentation set written.
4. FastAPI application: identity, liveness, readiness, metadata; configuration validation; JSON logging; request ids; one error envelope.
5. Dependencies installed into a local virtual environment, pinned in `requirements.txt`.
6. 28 automated tests written and passing.
7. Service started with uvicorn and every endpoint exercised over HTTP.
8. Smoke-test script run against the live service.
9. Git repository initialised with phase commits.
10. GitHub publication prepared; blocked on an access token (see the report).

## Phase 1 detail

Done and tested:

1. SQLAlchemy models for organisations, branches, departments, users, memberships, roles, permissions, invitations, sessions and the audit log.
2. Alembic migrations on SQLite, including downgrade. PostgreSQL has not been run yet.
3. Password hashing with Argon2id and a minimum length policy.
4. Tenant scoping helper with tests that attempt cross-tenant reads.
5. Append-only audit trail with a guard that refuses UPDATE and DELETE.
6. Permission catalogue (16 permissions) and seven system roles, seeded idempotently.

Next:

7. Login, logout and session revocation on top of the session table.
8. Permission checks in the service layer, with a test per role.
9. PostgreSQL row-level security policies.
10. Next.js website shell with the brand palette and Arabic RTL support.

Exit test: a scripted scenario where two organisations and four roles are
created, and the suite proves that each role sees only what it should and no
organisation sees another's rows.

## Standing rules

- No phase starts before the previous phase's tests pass.
- No paid service enters the stack at any phase.
- Documentation status is updated in the same commit as the code it describes.
