# Deployment guide

## Local, on Windows

1. Unzip the project into a folder.
2. Double-click `start.bat`. It creates `.venv`, installs `requirements.txt`, runs migrations, seeds roles, and starts the server at http://127.0.0.1:8000.
3. Double-click `create-owner.bat` once to create the owner account (or open `/setup` in the browser).
4. `reset-password.bat` changes a password and signs out every session for that account.

`start.bat` compares `requirements.txt` with a snapshot inside `.venv` and reinstalls when the file changes, so a new build needs no manual step.

## Hosted, on Railway

The repository carries everything the host needs: `Dockerfile`, `railway.json`, and `scripts/container_start.sh`.

1. Sign in to Railway with GitHub, create a project from the repository.
2. Attach a volume mounted at `/data`. This is the only step that matters.
3. Generate a domain in Networking.
4. Deploy. Nothing else has to be configured.

At start-up the app resolves what it was not told and prints it:

```
[start] database: /data/app.db
[start] volume dir: /data (mounted)
[start] uploads: /data/uploads
[start] alembic revision: <revision in the database>
[start] schema ok: 20 tables
[start] starting the server
```

If migrations fail, or the schema is not there afterwards, the script exits and the container stops rather than serving an empty database. The app repeats that check inside `create_app` for any other way of starting it.

## Configuration reference

| Variable | Default | Purpose |
| --- | --- | --- |
| `DAHEMA_DATABASE_URL` | SQLite on the volume, else `./dahema_dev.db` | Database |
| `DAHEMA_VOLUME_DIR` | `/data` | Where the durable files live |
| `DAHEMA_UPLOADS_DIR` | `<volume>/uploads` | Reserved location for files |
| `DAHEMA_SECRET_KEY` | generated once on the volume | CSRF derivation |
| `DAHEMA_ENVIRONMENT` | detected from the host, else `local` | Production behaviour |
| `DAHEMA_COOKIE_SECURE` | true in production | Session cookie over HTTPS only |
| `DAHEMA_PUBLIC_BASE_URL` | from the host's domain | Absolute links |
| `DAHEMA_EMAIL_PROVIDER` | `smtp` | `smtp`, `resend` or `brevo` |
| `DAHEMA_SMTP_*`, `DAHEMA_RESEND_*`, `DAHEMA_BREVO_*` | empty | Mail transport |

## Moving to PostgreSQL

Set `DAHEMA_DATABASE_URL` to a `postgresql://` URL. The start script migrates that database; nothing else changes. No query uses SQLite-only syntax, and the engine switches its SQLite settings by dialect.

## Verifying a deployment

- `GET /health` returns `{"status":"ok"}`.
- `/setup` creates the first owner, then refuses with 409.
- Sign in, import a file, open `/executive`, generate a report, download the PDF.
- The start log names the database path and the schema check result.

## Rolling back

Images are built from a commit; redeploying an earlier commit is the rollback. Migrations are additive where possible, and each migration file has a `downgrade` that was run on an empty database during development. A database backup is a copy of the file on the volume.
