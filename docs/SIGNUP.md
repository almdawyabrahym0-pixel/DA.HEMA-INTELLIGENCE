# Self-service sign-up

A visitor creates an account with a name, an email and a password, and starts
using the product immediately. No invitation, no owner-issued code: the product
is free while it is being finished.

## What happens when someone signs up

1. `POST /api/v1/auth/signup` with `full_name`, `email`, `password` (and an
   optional `organization_name`).
2. The person is created, then a **new organisation** is created with them as its
   owner. The workspace name is their name plus "workspace" unless they gave one,
   and the slug is derived from the email local part with a short random suffix
   so two similar sign-ups never collide.
3. The session is issued exactly as a login issues it: an httpOnly session cookie
   plus the paired readable CSRF cookie, and the same `LoginResponse` body with
   the access token and the principal.
4. The page sends them to `/app`, where every figure reads "No data" because the
   organisation is empty.

## Why each new account is isolated

The organisation is created inside the same transaction as the person, and the
membership that makes them its owner is the only membership they hold. Every
query in the product is scoped to the caller's `organization_id`, which comes
from the session, never from the request body. A new account therefore cannot see
another organisation's datasets, decisions, members or reports, and the test
suite proves it rather than assuming it (`test_a_new_account_sees_none_of_the_existing_data`).

## Protections

| Protection | How |
| --- | --- |
| Mass account creation | The sign-in rate limiter, keyed per client address and address-with-prefix `signup:`, so the eleventh attempt inside five minutes answers `429` with `Retry-After` |
| Duplicate addresses | A `409` with the standard error envelope; the unique index on `users.email` is the real guard |
| Weak passwords | The same 10-character minimum as everywhere else, enforced by request validation (`422`) |
| Session fixation | A brand new session is minted on sign-up; nothing from before it is reused |
| Enumeration | The `409` is unavoidable here (the person is creating the address, not asking about someone else's), and it says "sign in instead" rather than revealing anything else |

## Pages

- `/signup` — the form, in English and Arabic (the shared `assets/lang.js` applies
  the language and direction, so Arabic renders right-to-left).
- `/login` links to it ("New here? Create an account"), and `/signup` links back
  ("Already have an account? Sign in").

## Tests

`backend/tests/test_signup.py`, 8 tests: account created and used immediately,
duplicate refused, short password refused before anything is created, a new
organisation sees none of the existing data, the eleventh sign-up from one address
answers `429`, the page is served and wired, the two pages link to each other, and
the page is translated into Arabic.

Browser check: `/signup` at 390 px in Arabic renders `dir=rtl` with the Arabic
heading and button and no horizontal overflow; signing up in English lands on
`/app` with no console error and every figure showing "No data".
