# System Architecture - DA.HEMA Intelligence

**Status:** Phase 0. The foundation below exists and is tested. Every component
marked *Planned* does not exist yet.

## 1. Style: modular monolith

One deployable backend, internally split into modules with explicit boundaries:
each module owns its routes, service layer, models and tests, and talks to other
modules through service interfaces, not by reaching into another module's tables.

Chosen over microservices because the whole product must run on a laptop with no
budget: one process, one database, one command to start. Module boundaries keep
the option of extracting a service later if a real scaling need appears.

## 2. Layers

```
+-------------------------------------------------------------+
| Presentation   served HTML/CSS/JS from backend/app/web      |  Implemented
+-------------------------------------------------------------+
| Application    auth, orgs, users, permissions, API, jobs    |  Planned
+-------------------------------------------------------------+
| Domain         sales, inventory, procurement, production,   |  Planned
|                supply chain, finance, operations            |
+-------------------------------------------------------------+
| Intelligence   analytics, forecasting, optimisation,        |  Planned
|                simulation, recommendation, decision         |
+-------------------------------------------------------------+
| Infrastructure database, files, jobs, logging, monitoring,  |  Phase 0 (partly)
+-------------------------------------------------------------+
```

Implemented in Phase 0, inside the infrastructure and application edges:

- configuration loading and validation (`backend/app/core/config.py`)
- structured JSON logging (`backend/app/core/logging.py`)
- request correlation ids (`backend/app/core/request_id.py`)
- one error envelope for every failure (`backend/app/core/errors.py`)
- database engine factory and a real readiness probe (`backend/app/db/`)
- HTTP surface: identity, liveness, readiness, versioned metadata (`backend/app/api/`)

## 3. Request lifecycle (implemented)

1. Uvicorn receives the request.
2. `RequestIDMiddleware` reuses an inbound `X-Request-ID` or mints `req_<hex>`, stores it on `request.state`, and echoes it on the response.
3. Timing middleware adds `X-Process-Time-Ms`.
4. The route runs. Failures are converted by the registered handlers into
   `{"error": {"code", "message", "request_id", "details?"}}`.
5. The response leaves with the correlation header, so a log line and a client
   report can be tied together.

## 4. Technology decisions

| Decision | Choice | Reason |
| --- | --- | --- |
| Language | Python 3.10+ | The intelligence layer is Python; one language for API and engines keeps the stack small. |
| API framework | FastAPI | Typed request/response models, generated OpenAPI, async support, no licence cost. |
| ORM / access | SQLAlchemy 2.0 | Mature, supports both SQLite and PostgreSQL with the same models. |
| Database (settled) | SQLite | Zero configuration, no server, no account, nothing to pay for; the whole product runs with one double-click. |
| Production database | PostgreSQL, future only | Supported by configuration and by the ORM, but not deployed, not tested and not planned for the current phase. SQLite is the settled database until a real concurrency or size reason appears, with a migration plan and tests before any move. |
| Settings | pydantic-settings | Validated configuration, fails loudly on bad values instead of at request time. |
| Tests | pytest + httpx | Standard, free, fast. |
| Web (implemented) | Plain HTML, CSS and ES5-compatible JavaScript served by FastAPI | No build step, no Node at runtime, no bundler to break on a clean Windows machine; Arabic RTL is a real mirrored layout. |
| Charts | Plotly | Free, works in both notebooks and the browser. |
| Optimisation | Google OR-Tools, SciPy | Free solvers; no paid optimisation service. |
| Packaging | Docker Compose | Reproducible local stack without a paid platform. |

## 5. Boundaries and rules

- A module never imports another module's ORM models; it calls that module's service.
- The intelligence layer is pure: functions take data frames and parameters, return results plus diagnostics. No HTTP, no database session inside an algorithm.
- Every optimisation run returns solver status, objective value, variables, constraints and execution time, or an explicit infeasible/unbounded report. No fabricated results.
- Every forecast reports its evaluation metric on a holdout window, next to a naive baseline.
- Configuration comes from the environment only; secrets never appear in code or logs.

## 6. Deployment topologies

| Topology | Database | Status |
| --- | --- | --- |
| Local development | SQLite file | Implemented and tested |
| Docker Compose (API + PostgreSQL) | PostgreSQL 16 | Written, **not executed** (no Docker in the build environment) |
| Single host production | PostgreSQL + reverse proxy | Planned (Phase 8) |

## 7. Status summary

| Area | Status |
| --- | --- |
| API skeleton, config, logging, errors, health | Tested |
| Database connectivity | Tested (SQLite round trip); PostgreSQL untested |
| Schema, migrations | Planned (Phase 1) |
| Authentication, tenancy, RBAC | Planned (Phase 1) |
| Data management | Planned (Phase 2) |
| Analytics and dashboards | Planned (Phase 3) |
| Forecasting | Planned (Phase 4) |
| Inventory, procurement, production, finance | Planned (Phases 4-6) |
| Optimisation and simulation | Planned (Phase 6) |
| Decision management | Planned (Phase 7) |
| Website and portals | Planned (Phase 1 onward) |

## 8. Database decision (settled)

SQLite is the database of this project. It needs no server and no account, which is what the
zero-budget constraint requires, and it is what every test runs against.

PostgreSQL remains a future migration path only. The SQLAlchemy models and `DAHEMA_DATABASE_URL`
already accept a `postgresql://` URL, but no PostgreSQL deployment exists, no test exercises it, and
no part of the current phase depends on it. Any future move must come with a written migration plan,
a tested data migration and a reason measured in concurrency or data size.

## 9. The website folder

`backend/app/web/` is the interface that runs. `website/` is an early Next.js copy that is not
built, not served and not referenced by the install path; its own README says so. See
`docs/REPOSITORY_AUDIT.md` for the current state of every capability.
