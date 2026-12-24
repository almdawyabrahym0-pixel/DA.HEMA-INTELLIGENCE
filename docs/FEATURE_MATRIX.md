# Feature matrix

The fifteen modules the master prompt names, against what this repository actually contains on 2026-12-25 (commit `5abeff9`). Status is one of **Built**, **Partial**, **Not built**. Evidence names the file, route or test that proves it.

| # | Module | Status | What exists | What is missing |
| --- | --- | --- | --- | --- |
| 1 | Overview dashboard | Partial | The Overview page shows imported datasets, quality, KPI cards, the monthly trend and an audit trail; `/executive` is the executive view with period filter and saved views. | Branch, department, product and organisation filters; last-refresh indicator; the wider KPI list (orders, customers, inventory value, turnover, receivables). |
| 2 | Data Management Center | Partial | CSV and XLSX upload (single sheet or all sheets), type detection, quality report, cleaning, column operations, column mapping, import history. `backend/app/api/routes/data.py`, `backend/app/modules/data/`. | XLS, JSON, SQL Server, PostgreSQL, MySQL, SQLite and REST ingestion; scheduled synchronisation; incremental imports; encrypted stored credentials. |
| 3 | Data Quality Center | Partial | Quality score, missing cells, duplicates, invalid types and a plain-language issue list, computed at import and after each cleaning run. | A separate centre with correction approval, referential-integrity checks, outlier detection, quality trends over time and lineage. |
| 4 | Analytics Studio | Partial | KPI catalogue with definitions and formulas, period filter, previous-period comparison, margin KPIs, drill-down to rows, saved views, charts on the page. | Visual query builder, user-defined calculated metrics, SQL console, the wider chart set, sharing. |
| 5 | KPI management | Partial | Figures are computed from mapped column roles and each carries its definition, formula and columns. | Users cannot define their own KPI with target, owner, department, thresholds or version history. |
| 6 | Forecasting Center | Built (small) | Three models, holdout scoring, MAE and MAPE, chosen model, stated range, explicit projection wording, `/api/v1/data/datasets/{id}/forecast`, `docs/FORECASTING.md`. | Exponential smoothing, ARIMA, regression and tree models; model registry and versioning; per-SKU demand forecasting. |
| 7 | Optimization Engine | Built (small) | Linear programme over budget and storage constraints with a simplex written here, objective, binding constraints, sensitivity, solver status, `/api/v1/optimize`, `docs/OPTIMIZATION.md`. | Reorder-point and safety-stock formulas, multi-period plans, integer programming, scenario comparison UI. |
| 8 | Decision Intelligence Center | Partial | Decision records with evidence frozen at proposal time, propose, approve, reject, decided once, audit trail, `/decisions` page, `docs/DECISIONS.md`. | Issue detection, assigned owners, in-progress and completed states, outcome tracking, modification of a proposal. |
| 9 | Reports & Exports | Built | Frozen reports, CSV, XLSX with three sheets, a PDF written by this repository, a ready-to-send .eml, `/api/v1/reports/...`, `docs/REPORTING.md`. | Scheduled delivery, custom templates, organisation branding, report history retention policy. |
| 10 | Alerts & Notifications | Not built | Nothing beyond the audit trail. | All of it: thresholds, in-app notification centre, severity, preferences, role-based delivery. |
| 11 | Multi-tenant organisation management | Partial | Organisations, memberships, roles, invitations with acceptance, tenant isolation enforced in the service layer and tested. | Branches and departments UI, organisation profile editing, subscription metadata. |
| 12 | User & role management | Partial | Seven system roles, sixteen permissions, invitations, password reset script, session revocation. | Custom roles created in the UI, user suspension, permission editing screens. |
| 13 | Audit & security | Built (with gaps) | Append-only audit log, Argon2id, httpOnly cookies with CSRF, rate limiting, tenant isolation tests, security documentation in `docs/SECURITY.md`. | No CSP or security headers, no dependency lock file, no penetration test, no 2FA. |
| 14 | System settings | Partial | Language switch with real RTL, environment configuration, public base URL, cookie flags. | Timezone, date format, currency, theme, retention and notification preferences as user settings. |
| 15 | API & integrations | Partial | OpenAPI at `/docs` and `/openapi.json`, consistent error envelope, request ids, versioned prefix `/api/v1`. | API keys, webhooks, pagination metadata conventions beyond the current limits, integration connectors. |

## Reading this table

Nothing marked Partial is presented as complete in the interface: a page that cannot do something says so, and a figure whose input is missing prints "Not available" rather than zero. The gaps above are the work of Phases 2 to 7 in `docs/DEVELOPMENT_ROADMAP.md`.

