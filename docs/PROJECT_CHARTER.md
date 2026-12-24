# Project Charter - DA.HEMA Intelligence

**Product:** DA.HEMA Intelligence
**Category:** Decision Intelligence Operating System (DIOS)
**Vision:** Turn business data into smarter decisions.
**Status of this document:** approved scope for the product; implementation status is tracked per phase in [DEVELOPMENT_ROADMAP.md](DEVELOPMENT_ROADMAP.md).

## 1. Purpose

DA.HEMA Intelligence is an independent software product. It takes operational
business data (sales, inventory, procurement, production, finance), turns it into
forecasts and optimisation results, and converts those results into decisions
that a named human approves and that are measured afterwards against their
expected impact.

It is not a reporting tool with a prediction feature bolted on. The unit of
output is a **decision**: a recommendation with its problem statement, data,
objective, constraints, assumptions, alternatives, expected financial impact,
model version and approval state.

## 2. Scope

Ten business modules, specified in [MODULE_SPECIFICATIONS.md](MODULE_SPECIFICATIONS.md):

1. Core platform - tenancy, identity, roles, audit
2. Data management - import, profiling, quality
3. Business intelligence - KPIs, dashboards, reports
4. Demand intelligence - forecasting with honest evaluation
5. Inventory and supply - stock policy, replenishment
6. Procurement and production - sourcing and scheduling
7. Finance - cost, margin, cash
8. Optimisation and simulation engines
9. Decision management - the control tower
10. Security, audit and administration

## 3. Hard constraints

| Constraint | Consequence |
| --- | --- |
| **Zero budget** | Only free and open-source software. No paid APIs, no paid model endpoints, no paid database, no paid hosting tier. Every AI and optimisation capability must run locally. |
| **Honesty about state** | Nothing is called implemented or tested unless it was executed. Documentation carries the status of each part. |
| **Human approval** | Consequential actions (purchase orders, price changes, approvals above threshold) require an authorised human. The system recommends; it does not spend money on its own. |
| **Tenant isolation** | Tenant separation is enforced on the server and in the database, never only in the interface. |
| **Explainability** | Every recommendation carries its data, objective, constraints, assumptions, alternatives and model version. |

## 4. Technical direction

- Python 3.10+ backend, FastAPI, SQLAlchemy
- SQLite for zero-configuration local development, PostgreSQL in production
- Next.js + TypeScript + Tailwind for the web surface (Phase 1 onward)
- Pandas, NumPy, SciPy, scikit-learn, OR-Tools for analytics and optimisation
- Plotly for charts
- Docker Compose for a reproducible local stack
- Arabic RTL and English from the first user-facing screen

## 5. Definition of done for the product

The platform is complete when, on a clean machine, a new operator can install it
from the repository, load sample data, see real analytics, run a forecast whose
accuracy was measured on a holdout, run an optimisation that reports a solver
status, approve a recommendation, and see the audit trail of that approval -
with the automated test suite passing.

A good-looking website does not satisfy this definition.

## 6. Governance

- Phases advance only when the previous phase has a working, tested milestone.
- Every architectural decision that constrains later work is recorded in the
  relevant document under `docs/`.
- Test failures are fixed, not ignored or skipped.
- Documentation distinguishes **Planned**, **In development**, **Implemented**,
  **Tested** and **Production ready**.

## 7. Phase 0 status

Phase 0 (foundation) is delivered: repository structure, this documentation set,
a FastAPI service with health probes, structured logging, request correlation, a
consistent error envelope, and 28 automated tests that pass. The business
modules, the website and the database schema do not exist yet. The exact
verified evidence is in [PHASE_0_REPORT.md](PHASE_0_REPORT.md).
