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
| Presentation   Next.js website, portals, dashboards         |  Planned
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
| Local database | SQLite | Zero configuration; a developer runs the whole product with one command. |
| Production database | PostgreSQL | Row-level security, real concurrency, free and open source. |
| Settings | pydantic-settings | Validated configuration, fails loudly on bad values instead of at request time. |
| Tests | pytest + httpx | Standard, free, fast. |
| Web (Phase 1) | Next.js + TypeScript + Tailwind | Server rendering, RTL support, free. |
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
