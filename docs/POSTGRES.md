# PostgreSQL

SQLite is the zero-configuration local database. PostgreSQL is the production
target, and both are free and open source.

## What was actually verified here, and what was not

This environment has the PostgreSQL client tools (`psql`, `pg_dump`) but not
the server binary, and no Docker. A real PostgreSQL server therefore could not
be started, so **no migration has been run against a live PostgreSQL server in
this environment**. That is stated plainly rather than implied.

What was verified, and can be re-run:

| Check | How | Result |
| --- | --- | --- |
| Every table is expressible in PostgreSQL | `CreateTable(...).compile(dialect=postgresql.dialect())` for every model, in `backend/tests/test_postgres_compatibility.py` | passes for all 37 tables |
| The whole migration chain produces PostgreSQL DDL | `./scripts/postgres-schema.sh`, which runs `alembic upgrade head --sql` in offline mode | 831 lines of DDL, no errors; committed as `docs/postgres-schema.sql` |
| The engine builds for a PostgreSQL URL | `build_engine` with a `postgresql://` URL, in the same test file | engine and dialect report `postgresql` |
| No migration carries a SQLite-only construct | static scan for `PRAGMA`, `AUTOINCREMENT`, `sqlite_master`, `WITHOUT ROWID` | none found |
| Revision ids are unique and form one chain from one root | static scan of every migration header | one root, no duplicates, no unknown parents |

What is still owed, and needs a machine with a server: create the database, run
`alembic upgrade head`, start the app, and exercise a real workflow. The
commands are below.

## URL spellings

`DAHEMA_DATABASE_URL` accepts:

- `postgres://…` — what several hosting platforms export; normalised to `postgresql://`
- `postgresql://…`
- `postgresql+psycopg2://…` and `postgresql+psycopg://…` — driver-qualified
- `sqlite:///…` for local use

Anything else is refused at start-up rather than failing later at connection
time. Before this was checked, `postgres://` and `postgresql+psycopg2://` were
both refused with a validation error, which is exactly the string a hosting
platform hands you; that is now fixed and covered by a test.

## Running against a real server

```bash
createdb dahema
export DAHEMA_DATABASE_URL="postgresql://user:pass@localhost:5432/dahema"
cd /path/to/DA.HEMA-INTELLIGENCE
PYTHONPATH=backend .venv/bin/python -m alembic upgrade head
DAHEMA_DATABASE_URL="$DAHEMA_DATABASE_URL" .venv/bin/python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000
```

The start script checks the schema version before serving and stops instead of
serving an unmigrated database, so a forgotten migration is loud rather than
subtle.

## Notes that matter on PostgreSQL

- Foreign keys are enforced by default there, and the app switches them on
  explicitly for SQLite, so behaviour is the same on both.
- `JSON` columns are used for stored payloads (a report's frozen figures, a
  decision's evidence). They are read whole, never queried into, so the
  difference between SQLite's text storage and PostgreSQL's `json` type does
  not change behaviour.
- Every primary key is a UUID, so an id generated on one database is valid on
  the other, and a restored dump keeps its ids.
