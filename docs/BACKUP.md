# Backup and restore

## SQLite (the local install)

`scripts/backup.py` copies a database while it is being written, using SQLite's
own backup API rather than a file copy, and verifies the result before calling
it a backup: an integrity check, a table count, a row count and the schema
version it carries.

```bash
python3 scripts/backup.py save    --database /data/app.db --to /backups/app-2026-12-25.db
python3 scripts/backup.py verify  --backup /backups/app-2026-12-25.db
python3 scripts/backup.py restore --backup /backups/app-2026-12-25.db --database /data/app.db
```

A restore keeps the database it replaces, as `app.db.before-restore`, so a
restore made in a panic is itself reversible. Saving refuses to overwrite an
existing backup, because a backup step that silently replaces yesterday's copy
is worse than no backup step.

## What was actually proven

A backup and a restore were run against the real development database on
2026-12-25:

```
before:  organizations 1, decisions 8, users 3
save:    integrity ok, 37 tables, 634 rows, schema version f8a9b0c1d2e3
damage:  decisions deleted, users deleted
restore: integrity ok, 37 tables, 634 rows, schema version f8a9b0c1d2e3
after:   organizations 1, decisions 8, users 3
```

Four tests do the same thing against a migrated test database: a backup reports
its tables, rows and schema version; a restore brings deleted rows back and
leaves the replaced file aside; a file that is not a database is refused; and
saving never overwrites an existing backup.

## PostgreSQL (the production install)

```bash
pg_dump --format=custom --file=dahema-2026-12-25.dump "$DAHEMA_DATABASE_URL"
pg_restore --clean --if-exists --dbname="$DAHEMA_DATABASE_URL" dahema-2026-12-25.dump
```

`pg_dump` and `pg_restore` are present on this machine, but no PostgreSQL server
is (see docs/POSTGRES.md), so a dump and restore against a live PostgreSQL
database has **not** been run here. That is stated rather than implied.

## What is not built

- A schedule for backups. The command is one line, and putting it in cron or a
  platform scheduler is the operator's step; nothing in the app runs it.
- Off-site storage. A backup on the same disk as the database does not survive
  the failure it is meant to cover. Copying it elsewhere is deliberate manual
  work today.
- Retention and rotation: nothing deletes old backups, so the directory grows.
- Point-in-time recovery. This is a copy at a moment, not a log you can replay.
- Encrypting the backup file. It contains every row, including the audit trail.
