# Database Design - DA.HEMA Intelligence

**Status:** design only. Phase 0 creates no tables and no migrations. The only
verified database behaviour is a connection round trip used by the readiness
probe (`SELECT 1`), covered by tests in `backend/tests/test_db.py`.

## 1. Engine strategy

| Environment | Engine | Reason |
| --- | --- | --- |
| Local development | SQLite (`sqlite:///./dahema_dev.db`) | Zero configuration, no server to install, works offline. |
| Production | PostgreSQL 16 | Row-level security, real concurrency, JSONB, window functions. |

Both are reached through SQLAlchemy 2.0 with one set of models. Portable column
types only (no SQLite-only or PostgreSQL-only types in shared models), so the
same schema builds on both.

## 2. Tenancy model

Shared database, shared schema, tenant column on every tenant-owned table.

- `organizations` is the tenant root; every tenant-owned row carries `organization_id`.
- Every query is scoped by `organization_id` taken from the authenticated session, never from the request body.
- PostgreSQL row-level security policies are added in Phase 1 as defence in depth, with a `SET LOCAL app.organization_id` per transaction.
- Cross-tenant reads are covered by automated tests, not by review.

## 3. Planned entity groups

| Group | Tables |
| --- | --- |
| Identity and tenancy | organizations, branches, departments, users, memberships, roles, permissions, role_permissions, invitations, sessions |
| Master data | products, product_categories, warehouses, customers, suppliers, units_of_measure |
| Transactions | sales_orders, sales_order_lines, purchase_orders, purchase_order_lines, inventory_movements, production_orders, production_order_lines, finance_entries |
| Data management | data_sources, datasets, dataset_versions, import_jobs, import_errors, data_quality_reports |
| Intelligence | forecasts, forecast_runs, forecast_metrics, optimization_runs, optimization_results, scenarios, scenario_runs |
| Decisions | recommendations, recommendation_evidence, approvals, decision_outcomes, decision_reviews |
| Platform | audit_logs, notifications, job_runs, attachments |

## 4. Conventions

- Primary keys: UUID v4 in PostgreSQL; stored as `CHAR(36)`-compatible strings in SQLite via the same SQLAlchemy `Uuid` type.
- Timestamps: `created_at`, `updated_at` in UTC.
- Money: `NUMERIC(18, 4)` with an explicit currency column; never floating point.
- Enumerations: constrained strings, validated in the model layer.
- Foreign keys always declared with explicit delete behaviour. No silent cascade on business data.
- Every table that a user can change carries an audit trail entry through the audit service.

## 5. Migrations

Alembic, starting in Phase 1. Rules:

- One migration per change, generated and reviewed, never edited after it has been applied.
- Migrations run forward only; rollback scripts are written for destructive changes.
- Seed data lives in `scripts/`, not in migrations.

## 6. Integrity and quality

- Referential integrity enforced by the database, not only by the ORM.
- Import pipelines never discard invalid rows silently: every rejected row is written to `import_errors` with the reason, and the import report shows the counts.
- Unique constraints where the business rule demands it (for example one active membership per user per organisation).

## 7. What is verified today

| Item | Status |
| --- | --- |
| Engine factory for SQLite and PostgreSQL URLs | Implemented and tested |
| Connection round trip through the readiness probe | Tested |
| Failure reporting when the database is unreachable | Tested |
| Schema, migrations, RLS policies | Planned (Phase 1) |
