# Deploying on Railway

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
| `DAHEMA_EMAIL_PROVIDER` | `resend` |
| `DAHEMA_RESEND_API_KEY` | the key from your Resend account |
| `DAHEMA_RESEND_FROM` | a verified sender address |

With `smtp` (the default) nothing changes for a local install. The message built
for a report is the same either way: the transport only decides how it travels.
No key is committed and none is invented: without one, the send action refuses
and offers the `.eml` file, exactly as it does locally.

## What is still not solved

- One web process, one database file: no horizontal scaling while SQLite is the database.
- No automated backup of the volume. Download the volume, or move to PostgreSQL, before real data matters.
- The free plan's limits change; check Railway's own pricing page at signup rather than trusting a number in a document.
