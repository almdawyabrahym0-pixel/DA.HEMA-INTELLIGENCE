# Database sources

A source is a database the organisation already runs, which DA.HEMA reads from
to build a dataset. PostgreSQL, MySQL and SQLite are supported.

## What is stored

| Column | What it holds |
| --- | --- |
| `name` | What the organisation calls it |
| `kind` | `postgresql`, `mysql` or `sqlite` |
| `host`, `port` | Where it lives, for the two network kinds |
| `database` | Database name, or the file path for SQLite |
| `username` | The account it connects as |
| `password_encrypted` | The password, encrypted, never in clear text |
| `last_test_at`, `last_test_ok`, `last_test_message` | What happened the last time someone asked it to prove it is reachable |

The password is never returned by any endpoint. The API returns the shape of the
source and the result of its last test, and nothing else.

## How the password is protected

`backend/app/core/credentials.py` encrypts with Fernet, using a key derived from
the deployment's own secret key with PBKDF2-HMAC-SHA256 (100,000 iterations, a
fixed application salt). A stored value carries its format version, `v1:`, so a
future change of scheme is readable rather than ambiguous.

What this protects against: a stolen database backup, a copied database file, a
dump pasted into a ticket. What it does not protect against: someone who can
read both the database and the environment. That limit is stated here rather
than implied away.

If the secret key changes, stored credentials cannot be read, and the API says
so (`credential_unreadable`) instead of trying a wrong password against a
customer's database. A deployment with no secret key at all refuses to store a
password (`credential_key_missing`, 422) rather than storing it unprotected.

## Reads are bounded and read-only

* A pull takes either a table name or a query. A table name is checked against a
  strict identifier pattern before it is used.
* A query must start with `SELECT` or `WITH`, and must be a single statement.
  Anything else is refused before it reaches the customer's database, because a
  connector that can write is a connector that can destroy a table.
* The row limit is applied by the database: the statement is wrapped as
  `SELECT * FROM (<query>) AS dahema_read LIMIT <n>`, with `n` capped at 50,000.
  The server never reads a whole table and then trims it in memory.

## Drivers

`requirements.txt` pins `psycopg2-binary` for PostgreSQL and `PyMySQL` for
MySQL. If a deployment is missing one, the API answers `driver_missing` naming
the database kind rather than raising an import error at request time. The
container image build with these dependencies is not verified in this
environment; that is recorded in the roadmap rather than assumed.

## Endpoints

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/v1/data/sources` | List the organisation's sources |
| POST | `/api/v1/data/sources` | Register one |
| DELETE | `/api/v1/data/sources/{id}` | Remove one |
| POST | `/api/v1/data/sources/{id}/test` | Open a connection, run `SELECT 1`, record the result |
| POST | `/api/v1/data/sources/{id}/pull` | Read rows into a new dataset |

## The page

`/sources` lists every source with the result of its last test, adds a new one,
tests a connection and reads rows into a dataset without a terminal. A password
field is write-only: it is never sent back to the page, so the form can add a
source but cannot reveal one.

## What is not built yet

* Scheduled synchronisation. A pull happens when someone asks for it.
* Key rotation. Changing the secret key invalidates stored credentials, and
  there is no re-encryption path yet; the workaround is to save the source again.
