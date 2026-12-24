# Module Specifications - DA.HEMA Intelligence

Each module lists what it must do, its acceptance criteria and its current
status. Status vocabulary: **Planned**, **In development**, **Implemented**,
**Tested**, **Production ready**.

Module 01 is **in development**: its identity, tenancy, role and audit half is implemented and
tested (see [REPOSITORY_AUDIT.md](REPOSITORY_AUDIT.md) section I for the exact split). Every other
module is **Planned**. Phase 0 delivered the shared foundation described in
[SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md).

---

## Module 01 - Core platform

**Must do:** registration, login, logout, password management, organisations,
multi-tenancy, RBAC, permissions, organisation settings, branches, departments,
invitations, audit logs, notifications, localisation (Arabic RTL and English).

**Roles:** Super Admin, Organisation Owner, Administrator, Executive, Manager,
Analyst, Operational User, Viewer.

**Status: In development.** Implemented and tested: login, logout, session revocation, password
hashing (Argon2id), password reset, organisations, branches, departments, memberships, RBAC with 16
permissions and 7 system roles, tenant isolation, append-only audit log, localisation with a real
Arabic right-to-left layout, owner bootstrap. Not built yet: self-registration from the interface,
invitation acceptance, organisation settings screens, notifications, super-admin screens.

**Acceptance:** a user of each role sees exactly the capabilities of that role,
verified by authorisation tests; a user of one organisation can never read
another organisation's row, verified by tenant-isolation tests; every mutation
writes an audit entry.

**Status:** Planned (Phase 1).

---

## Module 02 - Data management

**Must do:** Excel and CSV import, SQL Server and PostgreSQL connections, REST
API integration, data preview, profiling, cleaning, missing-value and duplicate
detection, type validation, outlier detection, transformation, mapping, import
history, quality reports, dataset management.

**Acceptance:** an import of a file with known defects produces a report naming
every rejected row and the reason; nothing is dropped silently; the cleaned
dataset is reproducible from the source file plus the mapping.

**Status:** Planned (Phase 2).

---

## Module 03 - Business intelligence

**Must do:** KPI management with documented formulas, executive and operational
dashboards, analytics for sales, revenue, profitability, inventory, procurement,
production, finance, customers and suppliers, trend analysis, period comparison,
drill-down, interactive charts, report generation, Excel and PDF export.

**Acceptance:** every KPI on a dashboard links to its formula and source; a
period comparison on the sample dataset matches an independently computed value.

**Status:** Planned (Phase 3).

---

## Module 04 - Demand intelligence

**Must do:** historical demand analysis, moving average, exponential smoothing,
seasonality and trend detection, forecast evaluation, accuracy metrics,
prediction intervals, scenario comparison, demand planning.

**Acceptance:** each model is scored on a holdout window against a naive
baseline, and the result is shown with the model that lost marked as losing. No
accuracy claim without a measured holdout.

**Status:** Planned (Phase 4).

---

## Module 05 - Inventory and supply

**Must do:** stock positions, reorder points, safety stock, ABC/XYZ
classification, slow-moving and dead stock, replenishment proposals, transfer
suggestions.

**Acceptance:** a replenishment proposal states the demand forecast, lead time,
service level and the resulting quantity, and can be traced back to them.

**Status:** Planned (Phase 4).

---

## Module 06 - Procurement and production

**Must do:** supplier performance, purchase planning, price comparison,
production scheduling, capacity checks, bill-of-material explosion, material
requirements.

**Acceptance:** a production plan reports capacity violations explicitly instead
of silently producing an impossible schedule.

**Status:** Planned (Phase 5).

---

## Module 07 - Finance

**Must do:** cost and margin analysis, contribution margin, cash outlook,
budget versus actual, working capital indicators.

**Acceptance:** margin figures reconcile to the transaction data and state
whether cost is standard or actual.

**Status:** Planned (Phase 5).

---

## Module 08 - Intelligence and optimisation engines

**Must do:** reusable optimisation interfaces over NumPy, Pandas, SciPy,
scikit-learn and OR-Tools; linear programming, mixed-integer programming,
constraint programming, simulation and time-series analysis.

**Every run must return:** objective function, decision variables, constraints,
input validation, feasibility check, solver status, objective value, execution
time, model version and a plain-language explanation.

**Acceptance:** infeasible and unbounded models return that status, never a
fabricated solution; every solver call is covered by a test that asserts the
status.

**Status:** Planned (Phase 6).

---

## Module 09 - Decision management (control tower)

**Must do:** decision dashboard, business recommendations, priority scoring,
what-if analysis, scenario simulation, constraint management, expected financial
impact, decision history, approvals, explanations, tracking, actual versus
expected results.

**Every recommendation must carry:** problem description, relevant data,
business objective, constraints, assumptions, recommended action, alternative
scenarios, expected impact, model version, approval status.

**Acceptance:** a recommendation cannot be marked approved without an authorised
approver recorded, and its outcome can be compared to the expected impact after
the fact.

**Status:** Planned (Phase 7).

---

## Module 10 - Security, audit and administration

**Must do:** authentication hardening, session management, permission
enforcement, audit log, backup and restore procedure, monitoring, super-admin
operations.

**Acceptance:** see [SECURITY_DESIGN.md](SECURITY_DESIGN.md); each control there
is either tested or explicitly marked as not yet in place.

**Status:** Partly in place (Phase 0 foundation: error handling that does not
leak internals, request correlation, configuration validation). The rest is
planned.
