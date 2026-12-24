# Security Design - DA.HEMA Intelligence

**Status:** Phase 0. The controls marked *in place* are implemented and, where
noted, tested. Everything else is planned. This document states plainly what is
not yet protected, because a security document that overstates coverage is worse
than none.

## 1. Assets

- Tenant business data: sales, inventory, procurement, production, finance.
- Identity data: users, memberships, roles, sessions.
- Decision records and approvals, including who approved what and when.
- Configuration and secrets: database credentials, signing keys.

## 2. Threat model (summary)

| Threat | Impact | Mitigation | Status |
| --- | --- | --- | --- |
| Cross-tenant data access | Severe | Server-side tenant scoping on every query, PostgreSQL RLS, tenant-isolation tests | Planned (Phase 1) |
| Privilege escalation through the API | Severe | Permission checks in the service layer, not in the UI; authorisation tests per role | Planned (Phase 1) |
| Credential stuffing / brute force | High | Rate limiting, lockout with backoff, strong password hashing (Argon2id) | Planned (Phase 1) |
| Session theft | High | Short-lived tokens, rotation, secure cookie flags, server-side revocation | Planned (Phase 1) |
| Injection (SQL, command) | High | Parameterised queries only, no string-built SQL, no shell from request data | Partly: ORM-only access in place |
| Sensitive data in logs | Medium | Structured logging of identifiers, never payloads or secrets | In place by design; audit test planned |
| Information leakage in errors | Medium | Single error envelope, generic message on 500, detail logged not returned | In place and tested |
| Malicious file import (CSV/Excel) | High | Size limits, type validation, formula stripping, sandboxed parsing | Planned (Phase 2) |
| Tampering with decision records | High | Append-only audit log, no update path for approvals, hash chaining | Planned (Phase 7) |
| Dependency compromise | Medium | Pinned versions, small dependency set, review before adding | In place (pinned `requirements.txt`) |
| Secrets committed to git | Severe | `.env` ignored, `.env.example` only, no secrets in code | In place |

## 3. Controls in place today

1. **Configuration validation.** Bad values fail at startup, not at request time. The database URL must be SQLite or PostgreSQL; an invalid scheme is rejected with a validation error (tested).
2. **Error envelope without leakage.** Unhandled exceptions return `internal_error` with a request id; the exception text is logged, never returned (tested).
3. **Request correlation.** Every response carries `X-Request-ID`, so an incident report can be matched to logs.
4. **Secrets hygiene.** `.env` is ignored by git; `.env.example` carries no real values; no secret is read from code.
5. **Pinned dependencies.** Exact versions in `requirements.txt`, all free and open source.

## 4. Not yet in place (explicit)

- No authentication, no sessions, no users. The API is open on localhost only.
- No tenant model, therefore no tenant isolation. Do not expose this build to a network.
- No rate limiting.
- No HTTPS termination in the repository (left to the deployment layer).
- No audit log.
- No backup or restore procedure.

## 5. Rules for the implementation phases

- Authorisation is enforced in the service layer; the UI is a convenience, never the control.
- Tenant id comes from the authenticated session, never from the request body.
- Secrets come from the environment or a secret store; never from code, never in logs, never in an error message.
- Money-moving or externally visible actions require an authorised approver recorded in the database.
- Every security control added is covered by a test that fails when the control is removed.

## 6. Reporting

Security issues should be reported privately to the maintainer rather than in a
public issue. No bug bounty is offered; this is a zero-budget project.
