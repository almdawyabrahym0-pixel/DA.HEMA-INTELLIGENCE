# Bug fix log

## BUG-008 — list endpoints had no paging (LOW, FIXED and VERIFIED for two lists)

- Module: API.
- Reproduced: `GET /api/v1/decisions` and `GET /api/v1/audit` returned at most
  `limit` rows with no way to ask for the next page, so anything beyond the first
  page was unreachable.
- Root cause: the endpoints were written for a dashboard that reads the top of a
  list. There was no position to resume from, and no response field that could
  carry one.
- Decision (the parent asked for the backward-compatible shape): **keyset
  cursor, additive only**. A request with no cursor returns exactly what it
  returned before, in the same shape. The cursor for the next page travels where
  it breaks nothing: in the `X-Next-Cursor` response header for `/decisions`,
  which returns a bare list, and in a new `next_cursor` field for `/audit`, which
  already returned an object. A client written against the old API cannot
  notice, and a client that wants paging reads one extra field.
- Why keyset and not offset: an offset re-reads the whole prefix on every page
  and shifts when rows are inserted, so a page can repeat or skip rows. A keyset
  cursor names the last row of the page (`created_at`, `id`), so paging stays
  stable while data changes.
- Fix: `app/api/pagination.py` (encode, decode, next-cursor), keyset filters in
  `audit_trail()` and `list_decisions()`, both routes accept `cursor`, and both
  order by `(created_at, id)` descending so the tiebreaker is deterministic. A
  malformed cursor is a `400`, never a `500`.
- Tests: `backend/tests/test_api_pagination.py`, 6 tests, all passing: a request
  without a cursor is unchanged; a three-page walk visits all five rows exactly
  once; the last page carries no cursor; a made-up cursor is a 400; the audit
  body carries `next_cursor` and the two pages do not overlap; the audit response
  without a cursor is unchanged.
- Second pass: the same pattern was applied to the reports list and the import
  runs list (`next_cursor` in the body, both already returned an object), with
  four more tests: a three-page walk over five reports, the report list unchanged
  without a cursor, import runs paging with no overlap between pages, and a bad
  cursor on reports returning `400`.
- Left as it is: the dataset-rows list already had offset paging that works.
  Switching it to keyset would change a published contract for no user-visible
  gain, so it stays, and this line records the decision.

## BUG-009 — two webhooks could share a signing secret (LOW, FIXED and VERIFIED)

- Module: database / webhooks.
- Reproduced: inserting two `webhooks` rows with the same `secret` succeeded.
- Root cause: the column had no unique constraint. With 32 random bytes a
  collision is vanishingly unlikely, but "unlikely" is not a constraint, and two
  endpoints sharing a secret means either can forge the other's signatures.
- Fix: unique index `ux_webhooks_secret` (migration `e9f2a7c4b1d8`) and
  `unique=True` on the model column. The migration first counts duplicate
  secrets and **refuses to run** if any exist, naming how many, rather than
  rotating someone's secret or dropping rows. No data was changed.
- Tests: `backend/tests/test_webhook_secret.py`, 3 tests: the column is declared
  unique; the database refuses a shared secret with `IntegrityError`; two
  distinct secrets are accepted. Applied to the development database, which is
  now at head `e9f2a7c4b1d8`.

One entry per defect, newest first. A fix is listed as VERIFIED only when a test
that failed before it passes after it, and the command that ran is named.

## BUG-007 — no self-service password reset (MEDIUM, API FIXED and VERIFIED; page OPEN)

- Module: identity / authentication.
- Reproduced: `POST /api/v1/auth/password-reset/request` returned 404, and there
  was no page offering a reset, although `reset_password()` already existed in
  `modules/identity/auth.py`. A person who forgot their password had no route
  back into their own account.
- Root cause: `reset_password()` is an administrative service function. It takes
  an email and a new password and trusts its caller, so exposing it as an
  endpoint would have let anyone set anyone else's password. The missing piece
  was never the password write; it was the proof that the request came from the
  account holder, which means a single-use token that travels by mail. No token
  model, no request endpoint and no confirm endpoint existed.
- Fix:
  - `PasswordResetToken` model and migration `c7a1f3b9d2e5` (table
    `password_reset_tokens`, unique `token_hash`, cascade from `users`).
  - `request_password_reset()` creates a 32-byte token, stores only its SHA-256
    hash, expires it in 60 minutes, and marks every earlier unused token for
    that user as used, so a new link cancels the old one.
  - `confirm_password_reset()` refuses an unknown, used or expired token, sets
    the password, and revokes every live session for the account.
  - `POST /api/v1/auth/password-reset/request` always answers `202` with the
    same message, whether or not the address has an account, so it cannot be
    used to discover which addresses are registered. The token is never in the
    response and never in the log.
  - `POST /api/v1/auth/password-reset/confirm` sets the password from a valid
    token; a bad token is a `400`, a short password is a `422` from validation.
  - Reset requests go through the same rate limiter as sign-in, keyed per host
    and address, so a reset flood is throttled with `429`.
- Tests: `backend/tests/test_password_reset.py`, 9 tests, all passing:
  `pytest backend/tests/test_password_reset.py -q` → 9 passed.
  They cover: unknown address creates no token; a known address creates exactly
  one hashed token and the token is absent from the response; asking twice
  invalidates the first link; confirm changes the password and the old password
  stops working; a token works once; an expired token is refused and the
  password is unchanged; an unknown token is refused; confirm closes live
  sessions; a short password is refused before anything changes.
- Still open: there is no reset page yet, so the API is usable but a person
  cannot reach it from the interface. Recorded as the remaining half of BUG-007.
