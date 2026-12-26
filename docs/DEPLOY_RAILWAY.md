# Deploying on Railway

## Read this first: the database must not live in the container

A container filesystem is deleted with the container. A SQLite file at
`/data/app.db` survives only if `/data` is a mounted volume; without one, **every
deploy replaces the database, and every account, dataset, report and decision
with it**. That is exactly what happened on the hosted deployment on 2026-12-26:
the file was at `/data/app.db`, no volume was attached, and a deploy wiped it.

The deployment now says so instead of staying quiet:

```
GET /health/ready
{"components": {"storage": {"status": "at risk", "persistent": false,
  "note": "the database is a file on the container filesystem: a deploy replaces it"}}}
```

`persistent` is `true` for a server database, `false` for a SQLite file that is
not on a mount, and the overview page shows a red banner while it is `false`.

### Option A (recommended, free): a free Postgres, one variable

The application already speaks Postgres: `DAHEMA_DATABASE_URL` accepts
`postgres://` and `postgresql://`, `psycopg2-binary` is pinned in
`requirements.txt`, and the container runs `alembic upgrade head` before it
serves, so an empty database gets its schema on first boot.

1. Create a free project at neon.tech (free tier, no card) or use any Postgres
   you already run.
2. Copy its connection string (it looks like
   `postgresql://user:password@host/dbname?sslmode=require`).
3. Railway, the service, Variables, add `DAHEMA_DATABASE_URL` with that value.
4. Redeploy. `/health/ready` must report `"persistent": true`.

Nothing else changes: same code, same migrations, same pages. The database is
now outside the container, so a deploy cannot touch it.

### Option B: a volume at /data (check the plan first)

Railway, the service, Settings, Volumes, add a volume mounted at `/data`, then
redeploy. The app keeps using `/data/app.db` and `/data/.secret_key`, and
`/health/ready` reports `"persistent": true`. Volumes are billed against the
plan's monthly credit, so confirm the current plan allows one before relying on
this; Option A costs nothing.

### The proof that it worked

Create anything (a dataset, a report), deploy again, and read it back. If it is
still there, storage is durable. `storage.persistent` says the same thing before
anyone puts real data in.

This is the deployment the project is prepared for: one web service, SQLite on a
mounted volume, no card, no paid add-on. Everything here is configuration the
repository already carries.

## What the repository now provides

| File | Purpose |
| --- | --- |
| `railway.json` | Build with Nixpacks, start command, health check on `/health`, restart on failure |
| `Procfile` | The same start command for hosts that read a Procfile |
| `/setup` | First-run page that creates the owner account in a browser, closed as soon as one account exists |
| `/health` | The health check Railway polls |

The start command is:

```
alembic upgrade head && PYTHONPATH=backend python scripts/seed_reference_data.py && PYTHONPATH=backend uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*"
```

Migrations run before the app answers, roles are seeded idempotently, and
`--proxy-headers` makes the app honour the forwarded host and scheme Railway's
proxy sends.

## Zero configuration

Nothing has to be set in the dashboard. With a volume mounted at `/data`, the
app fills the rest itself at start-up and prints what it chose:

```
[startup] database: no DAHEMA_DATABASE_URL, using /data/app.db
[startup] secret key: generated once and saved to /data/.secret_key
[startup] cookies: secure=true because the environment is production
[startup] effective: environment=production database=/data/app.db uploads=/data/uploads cookie_secure=True
```

The secret is written once to `/data/.secret_key` and reused on every later
boot, so sessions survive a redeploy.

## Variables, if you want to override the defaults

| Variable | Value | Why |
| --- | --- | --- |
| `DAHEMA_DATABASE_URL` | `sqlite:////data/app.db` | Four slashes: three for the scheme, one for the absolute path on the volume |
| `DAHEMA_ENVIRONMENT` | `production` | Turns off debug behaviour |
| `DAHEMA_COOKIE_SECURE` | `true` | The session cookie is only sent over HTTPS |
| `DAHEMA_LOG_LEVEL` | `INFO` | Enough to see requests without noise |
| `DAHEMA_PUBLIC_BASE_URL` | `https://<your-domain>` | Optional; for anything that needs an absolute link |

Every setting uses the `DAHEMA_` prefix, which is what the application reads.

## The volume

One volume mounted at `/data`. The database file lives at `/data/app.db`, so it
survives a redeploy. Nothing else is written to disk: uploads are parsed and
stored as rows, and reports are generated in memory. There is a test that proves
an upload leaves no file behind (`backend/tests/test_deployment.py`).

## What changes if you move to PostgreSQL

Nothing in the code. Set `DAHEMA_DATABASE_URL` to a `postgresql://` URL and the
start command migrates that database instead. The engine switches its
SQLite-only settings by dialect, and no query in the codebase uses SQLite-only
syntax (`PRAGMA` is guarded, `strftime` calls are Python's, and there is no
`LIKE` that depends on SQLite's case folding).

## Email on a host that blocks SMTP

Free application hosts commonly block outbound SMTP. The transport is a setting:

| Variable | Value |
| --- | --- |
| `DAHEMA_EMAIL_PROVIDER` | `resend` or `brevo` |
| `DAHEMA_RESEND_API_KEY` | the key from your Resend account |
| `DAHEMA_RESEND_FROM` | a verified sender address |
| `DAHEMA_BREVO_API_KEY` | the key from your Brevo account |
| `DAHEMA_BREVO_FROM` | a verified sender address |

Both HTTPS transports are kept side by side, so an operator who has keys for
either can switch with one variable. `DAHEMA_BREVO_FROM` may be a plain address
or `Name <address>`.

With `smtp` (the default) nothing changes for a local install. The message built
for a report is the same either way: the transport only decides how it travels.
No key is committed and none is invented: without one, the send action refuses
and offers the `.eml` file, exactly as it does locally.

## What is still not solved

- One web process, one database file: no horizontal scaling while SQLite is the database.
- No automated backup of the volume. Download the volume, or move to PostgreSQL, before real data matters.
- The free plan's limits change; check Railway's own pricing page at signup rather than trusting a number in a document.
