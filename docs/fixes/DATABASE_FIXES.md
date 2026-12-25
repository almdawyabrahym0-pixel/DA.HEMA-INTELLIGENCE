# Database fixes

Every change to the schema, why it was needed, how it was applied, and how it
would be rolled back.

## Migration `c7a1f3b9d2e5` — password reset tokens

- **Adds** table `password_reset_tokens`: `id`, `user_id` (FK to `users`, cascade
  on delete), `token_hash` (unique, 128), `expires_at`, `used_at` (nullable),
  `created_at`, `updated_at`, plus an index on `user_id`.
- **Why**: BUG-007 needs a place to keep a single-use, expiring proof that a
  reset request came from the account holder. Only the hash is stored.
- **Applied**: `alembic upgrade head` against a fresh throwaway database as part
  of the test fixtures (`migrated_engine`), and against the development database
  `/tmp/ui2.db`.
- **Rollback**: `alembic downgrade -1` drops the index and the table. Nothing
  else references it, so the downgrade is clean.
- **Data impact**: none on existing rows. The table starts empty.
- **Production note**: additive only. No column is dropped, renamed or retyped.

## Migration `e9f2a7c4b1d8` — one webhook secret per row

- **Adds** unique index `ux_webhooks_secret` on `webhooks.secret` (BUG-009).
- **Pre-flight**: the migration counts secrets shared by more than one row and
  raises with that count if any exist. It does not rotate, dedupe or delete:
  changing a signing secret silently would break a live integration.
- **Applied**: `alembic upgrade head` against the development database; head is
  now `e9f2a7c4b1d8`.
- **Rollback**: `alembic downgrade -1` drops the index. No column changes.
- **Production note**: additive. If the pre-flight fails on production, rotate
  the named secrets first, then run it again.

## Revision id collision avoided

The first draft of this migration reused `d4e5f6a7b8c9`, which already belongs to
`decision_records`. Alembic refused the chain with "Revision d4e5f6a7b8c9 is
present more than once", exactly the failure recorded as BUG-003. The id was
changed to a free one and the chain was recomputed to confirm a single head
(`f8a9b0c1d2e3` → `c7a1f3b9d2e5`).

## Checked and left alone

- Webhook `secret` uniqueness (BUG-009): a unique index cannot be added safely to
  a live table without first proving no duplicates exist, and a failed migration
  on production data is worse than the documented risk. Left OPEN and documented;
  the fix will be a pre-flight duplicate check plus the constraint.
- Every other table: relationships, foreign keys and indexes were inspected by
  `test_database_integrity.py` and `test_schema_constraints.py`; no missing
  constraint was found that is safe to add without a data audit first.
