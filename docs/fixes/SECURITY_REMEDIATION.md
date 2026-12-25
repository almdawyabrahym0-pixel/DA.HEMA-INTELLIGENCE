# Security remediation

Findings that were confirmed, what was done about them, and what remains open.
A finding is only marked resolved here when a test proves the hole is closed and
also proves a legitimate caller still gets through.

## Resolved

| ID | Finding | Remediation | Test |
| --- | --- | --- | --- |
| BUG-001 | SSRF through webhook URLs: loopback, private and cloud-metadata targets were fetched and their response recorded | The resolved address is checked before the request; non-public targets are refused and recorded as refused | `backend/tests/test_webhooks.py` |
| BUG-002 | Database URL schemes exported by hosting platforms were refused at start-up | Scheme normalisation instead of refusal | `backend/tests/test_config.py` |
| BUG-007 | No self-service password reset | Single-use hashed token, 60-minute expiry, previous tokens invalidated on a new request, live sessions revoked on use, identical answer whether or not the address exists, rate limited | `backend/tests/test_password_reset.py` (9) |
| BUG-012 | Three pages ignored the chosen language | Shared `assets/lang.js` applies `lang`, `dir` and the dictionary | Chrome check, `UX_TEST_REPORT.md` |

## Rules the reset feature holds itself to

- The token is never in an API response and never in a log line; only its SHA-256
  hash is stored.
- The request endpoint cannot be used to enumerate accounts: same status, same
  message, same shape, whether the address exists or not.
- A token works once, expires in 60 minutes, and every earlier token for that
  account is invalidated when a new one is requested.
- Using a token revokes every live session, so a stolen session does not survive
  the reset.
- Requests are rate limited per host and address, with `429` and `Retry-After`.

## Verified as already present, not changed

Argon2id password storage with a 10-character minimum; session tokens stored as
SHA-256 hashes with revocation checked on every request; CSRF tokens required on
state-changing requests and compared in constant time; `HttpOnly` and
`SameSite=Lax` session cookies with `Secure` following the deployment; CSP
without third-party origins; a 25 MB upload cap read before parsing; analytics
column names validated against the dataset rather than interpolated into SQL;
data-source SQL restricted to `SELECT`/`WITH` with no semicolon.

## Open, not resolved

- Dependency CVE audit: BLOCKED, no advisory feed reachable and no `pip-audit`.
- Multi-worker rate limiting: the limiter is per-process; a multi-worker
  deployment multiplies the allowance. Documented, not fixed.
- Session expiry by elapsed time: the 12-hour lifetime is tested at the token
  level, but no real 12-hour wait was performed.
