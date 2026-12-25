# Database integrity and regression report

Phase 3. Two things are recorded here: what the database guarantees under the
audit's own tests, and the regression position after every fix so far.

## Integrity, executed

Nineteen tests across two files: eleven already in the suite
(`test_schema_constraints.py`, written with the build) and eight added in this
phase (`test_database_integrity.py`). All pass.

| Guarantee | How it is proven | Result |
| --- | --- | --- |
| Organisation slug is unique | insert two with the same slug | PASS, refused |
| Branch code is unique inside an organisation | two branches, same code | PASS, refused |
| A membership is unique per organisation and user | two memberships for one user | PASS, refused |
| User email is unique | two users, one address | PASS, refused |
| A role in use cannot be deleted | delete a role a membership holds | PASS, refused by the foreign key |
| Deleting an organisation removes its branches | delete the parent | PASS |
| Deleting an organisation removes its decisions | delete the parent | PASS, added this phase |
| Deleting a decision removes its notifications | delete the decision | PASS, added this phase |
| Deleting a report removes its delivery schedules | delete the report | PASS, added this phase |
| A dataset cannot be saved without a name | insert with a null name | PASS, refused by the not-null rule |
| A dataset cannot point at an organisation that does not exist | insert an orphan | PASS, refused by the foreign key |
| A write that fails halfway leaves nothing | flush a row, roll back, count | PASS, the count is unchanged |
| Ids are UUIDs | inspect the column type and a generated value | PASS |

Foreign keys are enforced because the engine switches `PRAGMA foreign_keys=ON`
on every SQLite connection. Without it SQLite ignores them silently, so this is
the single most important line in the database layer and it is covered.

## A schema observation, not a defect

Two webhooks may hold the same `secret` value: nothing enforces uniqueness on
that column. In practice the secret is 32 random bytes from `secrets`, so a
collision is not a realistic event, and the test asserts the current behaviour
so that if someone adds the constraint the test fails loudly and the documents
get updated rather than drifting.

## Volume

Five thousand rows written to one dataset and read back, on SQLite:

```
volume: 5000 rows written in 0.17s, read in 0.05s
```

The test asserts a write under twenty seconds and a read under five, which are
deliberately loose: they catch a collapse, not a slow day. The numbers above are
the real ones from this machine.

## Migrations

| Check | Result |
| --- | --- |
| The chain applies from an empty database | PASS, all 22 migrations |
| The chain reverses to base | PASS |
| Revision ids are unique, one root, every parent known | PASS (added in the Phase 8 build work) |
| PostgreSQL DDL is generated from the same chain | PASS, 831 lines (`docs/postgres-schema.sql`) |
| A migration is applied against a live PostgreSQL server | BLOCKED, no server in this environment |

## Regression position

Every fix in this audit so far, and the tests run after it:

| Fix | Commit | Tests after |
| --- | --- | --- |
| Webhook SSRF guard | `ff700e9` | 9 webhook tests, 48 across the five security files |
| Database URL spellings | `c99933e` | 6 compatibility tests, 17 with config and migrations |
| Duplicate migration revision | `c092e96` | migration chain up, down, up |
| Error envelope on three pages | `367f0c8`, `87fce0a` | 14 key and webhook tests |
| Alerts page padding | `4bd3f5c` | 12 alert and notification tests |
| Nine unused imports | `68eb0e0` | 116 across the seven touched modules |
| Negative-path API tests | `d57ff2f` | 42 new, 0 failures |

The full-suite count at the last measurement was 461 before this audit's own
additions; the additions since are 42 negative-path, 8 integrity, 6 PostgreSQL
compatibility, 7 alerts, 6 delivery, 7 webhooks, 7 API keys, 9 members and 4
backup tests. A single full-suite number is measured in Phase 9 and reported
there rather than reconstructed here by addition, because a sum of parts is not
the same as a run.

## What this phase did not do

- No concurrency test: two writers racing on the same row is not exercised.
- No PostgreSQL behaviour: constraints there are enforced by default, which is
  the same result by a different route, but it was not run.
- No index analysis beyond the volume test: `EXPLAIN` plans were not collected.
