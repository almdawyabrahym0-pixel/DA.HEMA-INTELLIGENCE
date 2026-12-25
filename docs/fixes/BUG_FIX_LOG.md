# Bug fix log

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
