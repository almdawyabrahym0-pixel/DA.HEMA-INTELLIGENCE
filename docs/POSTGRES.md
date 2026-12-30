# PostgreSQL

SQLite is the zero-configuration local database. PostgreSQL is the production
target, and both are free and open source.

## What was actually verified, and how

**Verified on a real server on 2026-12-30**, against PostgreSQL 16.2 (the
binaries the `pgserver` package ships, started locally for the check):

| Check | How | Result |
| --- | --- | --- |
| The whole migration chain runs on PostgreSQL | `alembic upgrade head` against a fresh database | 0 errors, every table created |
| The chain reverses | `alembic downgrade base` | 0 errors, every table dropped |
| And runs again from empty | `alembic upgrade head` a second time | 0 errors |
| The application works on it | `backend/tests/test_postgres_live.py`: sign-up, sign-in, import, dashboard, forecast, report and its PDF, decision propose and approve, two-organisation isolation, rate-limit counters | 7 tests, 7 passed |
| Every table is expressible in PostgreSQL | `CreateTable(...).compile(dialect=postgresql.dialect())` for every model, in `backend/tests/test_postgres_compatibility.py` | passes for all tables |
| The whole migration chain produces PostgreSQL DDL | `./scripts/postgres-schema.sh`, which runs `alembic upgrade head --sql` in offline mode | 831 lines of DDL, no errors; committed as `docs/postgres-schema.sql` |
| No migration carries a SQLite-only construct | static scan for `PRAGMA`, `AUTOINCREMENT`, `sqlite_master`, `WITHOUT ROWID` | none found |
| Revision ids are unique and form one chain from one root | static scan of every migration header | one root, no duplicates, no unknown parents |

The live tests are the ones that would catch the differences SQLite hides: a
UUID that comes back as a `UUID` object rather than a string, foreign keys that
are enforced by default, `JSON` columns with a real type, and `RETURNING` on
insert. They skip themselves when `DAHEMA_TEST_POSTGRES_URL` is unset, and the
`postgres` job in `.github/workflows/ci.yml` sets it against a `postgres:16`
service on every push.

To run them yourself:

```bash
export DAHEMA_TEST_POSTGRES_URL="postgresql://user:pass@localhost:5432/dahema_test"
python -m pytest backend/tests/test_postgres_live.py -v
```

The database needs no preparation: the tests run the migrations themselves and
create their own organisations with unique addresses.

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
