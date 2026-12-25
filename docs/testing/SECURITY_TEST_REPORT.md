# Security test report

Phases 4, 5 and 7: authentication, authorisation, tenant isolation, and the
OWASP-style pass. Everything below was executed unless it says otherwise.

## Authentication

| Test | Expected | Result |
| --- | --- | --- |
| Valid credentials | 200 with a token and a session cookie | PASS |
| Wrong password | 401, and an `auth.login_failed` audit row | PASS |
| Unknown email | 401 with the same body as a wrong password, so the response does not reveal whether an account exists | PASS |
| Empty credentials | 422 | PASS |
| Sign-out then reuse the token | 401 | PASS |
| Eleven failed attempts for one address | the eleventh is 429 with retry-after | PASS |
| Password shorter than ten characters | refused | PASS |
| Expired session | 401 | PLANNED — the 12-hour lifetime is in code and the comparison is exercised, but no test waits out an expiry or forges an expired row |
| Password reset by a person | — | NOT IMPLEMENTED: the service function exists, no route and no page call it (BUG-007) |

## Authorisation: the role matrix

Importing a dataset, by role:

| Role | Expected | Observed |
| --- | --- | --- |
| viewer | 403 | 403 |
| analyst | 201 (the role carries `data.import` by design) | 201 |
| manager | 201 | 201 |
| administrator | 201 | 201 |
| owner | 201 | 201 |

Approving a decision, where the owner proposes and the role under test approves:

| Role | Expected | Observed |
| --- | --- | --- |
| viewer | 403 | 403 |
| analyst | 403 | 403 |
| executive | 200 | 200 |
| owner | 200 | 200 |

Two further separations are proven elsewhere: an executive who may approve is
refused when preparing a purchase order (`procurement.write`), and no API key of
any scope may approve a decision.

## Tenant isolation

Two organisations, each with its own owner, created for the test. One creates the
resource; the other tries to reach it. Fifteen cases, all PASS, all answered 404
where a specific id was addressed:

| Resource | Attempt by the other organisation | Result |
| --- | --- | --- |
| Dataset | read by id | 404, name absent from the body |
| Dataset | read its profile | 404 |
| Decision | read by id | 404 |
| Decision | approve | 404 |
| API key | revoke | 404 |
| Member | suspend | 404 |
| Webhook | delete | 404 |
| Notifications | list | other organisation's rows absent |
| Alerts | list | other organisation's rows absent |
| Report | read by id | 404 |
| Report | download the PDF | 404 |
| Report | absent from the list | PASS |
| Report schedule | run now | 404 |
| Report schedule | delete | 404 |
| Report schedule | absent from the list | PASS |
| Purchase order | confirm | 404 |
| Purchase order | download the message | 404 |
| Audit trail | list | other organisation's entries and id absent from the body |
| Saved view | absent from the list | PASS |
| Saved query | run | 404 |
| Saved query | delete | 404 |
| Saved query | absent from the list | PASS |

**No cross-tenant access was found.** Not one attempt returned data belonging to
the other organisation, and the two cases that could have leaked through a list
or an error body did not.

## OWASP-style pass

| Area | What was checked | Result |
| --- | --- | --- |
| A01 Broken access control | every route depends on `require_permission`, the service layer checks again, the role matrix above, and 22 cross-tenant attempts | PASS |
| A02 Cryptographic failures | Argon2id passwords, SHA-256 hashed session tokens, hashed API keys, PBKDF2 plus Fernet for stored source credentials, `Secure` cookies when the run is hosted | PASS |
| A03 Injection | column names in the query builder are checked against the dataset's own columns; data-source SQL requires SELECT or WITH, forbids semicolons, and validates a table name against an identifier pattern; no user string is concatenated into SQL anywhere in `backend/app` | PASS |
| A04 Insecure design | approving and ordering are separate permissions; a decision needs an outcome or a note to close; detection proposes and never approves; no key may approve | PASS |
| A05 Security misconfiguration | CSP without third-party origins, frame denial, nosniff, referrer policy, HSTS over HTTPS, no debug output in responses, secrets from environment or a generated file | PASS |
| A06 Vulnerable components | 23 runtime dependencies, `pip check` clean; **no CVE audit was run** because this environment has no network to an advisory database and no `pip-audit` installed | BLOCKED |
| A07 Identification and authentication failures | lockout after ten attempts, 12-hour sessions, revocation on sign-out, no user enumeration | PASS |
| A08 Software and data integrity | webhook deliveries signed with HMAC-SHA256 over the exact bytes, verified by a receiver; reports frozen at generation | PASS |
| A09 Logging and monitoring | every privileged action audited with actor, entity and payload; no secret is written to a log or an audit row | PASS |
| A10 Server-side request forgery | a webhook may not address a loopback, private, link-local, reserved or metadata address, checked at registration and again before every send | PASS, fixed in `ff700e9` |

## Findings from these phases

| ID | Severity | Finding | Status |
| --- | --- | --- | --- |
| BUG-001 | HIGH | Webhook SSRF with a readable channel through the delivery record | FIXED |
| BUG-007 | MEDIUM | No password reset a person can perform | OPEN, named |
| BUG-009 | LOW | Two webhooks may hold the same secret value; nothing enforces uniqueness on that column, which is harmless with 32 random bytes but undocumented | OPEN, documented |

## Blocked, and why

| Item | Reason |
| --- | --- |
| A signed-in session against the production deployment | No production credentials in this environment, and the brief forbids bypassing authentication |
| Dependency CVE audit | No network to an advisory database and no `pip-audit` installed |
| PostgreSQL behaviour under these tests | No server binary and no Docker here |
| Session expiry by elapsed time | Would need a clock manipulation or a forged row; the comparison is covered, the passage of twelve hours is not |
| Rate limiting across several workers | The limiter is in-process by design; a multi-worker test would need a shared store that does not exist yet |

## What this report does not claim

It does not claim the application is secure. It claims that the listed tests were
executed and passed, that no cross-tenant access was found by them, and that the
gaps above are known and named. A scanner reporting nothing is not evidence, and
none was used as evidence here.
