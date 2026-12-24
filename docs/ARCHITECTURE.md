# Architecture

## Shape

One Python process serves everything: the JSON API under `/api/v1`, the web pages, the static assets, and the generated files. There is no separate frontend build, no Node runtime in production and no CDN dependency.

```
browser
  |  HTTPS (host proxy, forwarded headers honoured)
  v
FastAPI app  (backend/app/main.py)
  |-- middleware: request id, timing, CORS when configured, exception handlers
  |-- routes: health, meta, auth, audit, data, reports, invitations,
  |           optimization, decisions, setup
  |-- services: identity, data, analytics, optimization, decisions, reports, notifications
  |-- SQLAlchemy 2.0 sessions, one per request, committed or rolled back by the dependency
  v
database: SQLite file on a mounted volume (default), PostgreSQL by configuration
```

## Layers and why they exist

| Layer | Location | Responsibility |
| --- | --- | --- |
| HTTP | `backend/app/api/routes/` | Parse and validate input, translate service errors into status codes, never contain business rules |
| Access control | `backend/app/modules/identity/` | Sessions, permissions, roles, memberships, tenant scope |
| Domain services | `backend/app/modules/*/service.py` | All business rules and every database query, each scoped by `principal.organization_id` |
| Analytics | `backend/app/modules/analytics/` | KPI computation, series, forecasting models |
| Optimisation | `backend/app/modules/optimization/` | Linear programme construction and the simplex solver |
| Reports | `backend/app/modules/reports/` | Frozen report payloads, CSV, XLSX, PDF writer, email message construction |
| Notifications | `backend/app/modules/notifications/` | Transport choice: SMTP or an HTTPS email API |
| Persistence | `backend/app/db/`, `migrations/` | Engine, session factory, schema versions |
| Presentation | `backend/app/web/` | Eight pages plus their JavaScript; no framework |

## Tenancy

`Principal` carries the user, the organisation and the permission set. Every service function takes the principal and filters by its organisation. A row belonging to another organisation is reported as not found, not as forbidden, so the API does not confirm that it exists. Tests cover reads, writes, exports and downloads across two organisations.

## Authentication

Sign-in returns a session token. The browser receives it in an httpOnly cookie; API clients use the bearer header. Requests authenticated by the cookie must echo a CSRF token on state-changing methods, derived from the server secret and the session token when a secret is set. Sessions are rows in the database, so logout and password changes revoke them.

## Configuration

All settings use the `DAHEMA_` prefix and are read once at start-up. On a host with a mounted volume and nothing configured, the app resolves the database, the uploads directory and a secret itself, and prints what it chose. The same resolver is used by the app, by Alembic and by the seed script, so migrations and the running application cannot point at different databases.

## Deployment topology

A single container: `scripts/container_start.sh` runs migrations, seeds reference data, checks the schema, and only then starts uvicorn with proxy headers. The database file lives on the mounted volume at `/data/app.db`. Uploaded files are not written to disk at all: their contents are parsed and stored as rows, which is why a volume only has to hold the database.

## Deliberate constraints

- SQLite by default, PostgreSQL supported but not yet exercised in production.
- No background worker: everything runs inside the request, which is honest for the current data sizes and would need revisiting for scheduled jobs.
- No frontend framework, so the pages are small and load fast, at the cost of manual DOM code.
