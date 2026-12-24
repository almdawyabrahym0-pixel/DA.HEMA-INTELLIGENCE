# Security audit

Written against commit `5abeff9`. Each line states what is implemented, where, and how it is tested. Gaps are listed as gaps.

## Authentication and sessions

| Control | State | Where | Test |
| --- | --- | --- | --- |
| Password hashing | Argon2id via argon2-cffi | `modules/identity/security.py` | `test_api_auth.py` |
| Session storage | Rows in `sessions`, revocable | `modules/identity/auth.py` | logout and revocation tests |
| Session cookie | httpOnly, SameSite=Lax, 12 hours, `Secure` when configured or hosted | `api/routes/auth.py`, `core/config.py` | cookie flag tests |
| CSRF | Header `X-CSRF-Token` required on unsafe methods for cookie-authenticated requests, derived from the server secret | `api/deps.py` | five CSRF tests |
| Failed-login rate limit | 10 attempts per five minutes per address and email, 429 with Retry-After | `core/ratelimit.py` | two tests |
| Password reset | Local script, revokes every session for that account | `scripts/create_owner.py` | manual |

## Authorisation

- Sixteen permissions, seven system roles, enforced in the service layer with `enforce_permission`, not only in routes.
- Tenant isolation by `principal.organization_id` in every query; a foreign row is a 404.
- Tests: cross-organisation reads, exports, report downloads, decision reads and invitation lists.
- Gap: no per-row field-level permissions, and no custom roles created from the interface.

## Input and output

- Pydantic models validate every request body and query parameter; file uploads are limited to 25 MB and to CSV and XLSX.
- XLSX is read with `openpyxl` in values-only mode: formulas are never executed, so a spreadsheet cannot run code.
- The PDF writer escapes text and writes only the base-14 font, so a crafted value cannot inject PDF operators.
- Output is escaped by the DOM (`textContent`) rather than assembled into HTML strings.
- Gap: no Content-Security-Policy or other security headers yet; no dependency lock file, so a fresh install can resolve a different patch version.

## Data handling

- Audit log is append-only through the service layer; no update or delete path exists.
- Passwords, tokens and connection strings are never logged: the logging configuration records method, path, status and request id only.
- Secrets live in the environment or on the volume (`/data/.secret_key`), never in the repository; `.gitignore` excludes `.env`, `*.db` and `.secret_key`.
- Gap: uploaded files are held in memory and parsed, not written to disk, but there is no antivirus scan; a hostile spreadsheet is only bounded by size and by the parser.

## What an attacker would try, and what happens

| Attempt | Result |
| --- | --- |
| Password guessing | Rate limited after ten failures per five minutes |
| Stealing the session token from JavaScript | Impossible: the cookie is httpOnly |
| Cross-site write using the victim's cookie | Refused: no CSRF header, 403 |
| Reading another organisation's data by guessing an id | 404 |
| Uploading a malicious spreadsheet with formulas | Formulas are never evaluated |
| Injecting SQL through a filter | All queries are parameterised through SQLAlchemy |
| Reading the audit trail without permission | 403, and the attempt is itself audited |

## Gaps, in priority order

1. No security headers (CSP, X-Frame-Options, Referrer-Policy).
2. No dependency lock file; versions are pinned but transitive versions are not.
3. No two-factor authentication.
4. No automated dependency vulnerability scan in CI.
5. No penetration test has been run against the deployed instance.
6. Rate limiting is per process and resets on restart.
