# Security review

A pass over the code as it stands, what was checked, what was found, and what is
still open. Findings that were fixed are in the code with a test; findings that
were not fixed are named here rather than left for someone to discover.

## What was checked, and what it showed

| Area | Where | Result |
| --- | --- | --- |
| Password storage | `modules/identity/security.py` | Argon2id, minimum 10 characters, verification failure is a plain "false" rather than an exception that leaks detail |
| Sessions | `modules/identity/auth.py` | 12-hour lifetime, token stored as a SHA-256 hash, revocation checked on every request, account and membership status re-read each time |
| Authorisation | `modules/identity/access.py` | every route depends on `require_permission`, and the check is repeated in the service layer, so a new route that forgets the dependency still hits the service check |
| Cross-site request forgery | `api/deps.py` | a token derived per session, required on state-changing requests, compared in constant time |
| Cookies | `api/routes/auth.py` | session cookie is `HttpOnly` and `SameSite=Lax`; `Secure` follows `DAHEMA_COOKIE_SECURE`, which the host detection turns on for a hosted run |
| Security headers | `core/headers.py` | CSP with no third-party origins, no framing, `form-action 'self'`, `base-uri 'self'`, nosniff, referrer policy, HSTS when the request arrived over HTTPS |
| Uploads | `api/routes/data.py` | a hard 25 MB cap read before parsing, so a large file is refused rather than buffered |
| SQL from user input | `modules/analytics/query.py` | grouping and aggregation run over stored rows with column names checked against the dataset's own columns, not interpolated into SQL |
| SQL from a data source | `modules/data/sources.py` | a table name must match a letters/digits/dots/underscores pattern; a query must start with SELECT or WITH and contain no semicolon, and is wrapped as a subquery |
| Outbound requests | `modules/webhooks/service.py` | **fixed in this pass**: see below |
| Database URL handling | `core/config.py` | **fixed earlier tonight**: a URL scheme outside the accepted set is refused at start-up |
| Secrets in logs | whole tree | passwords, tokens and key secrets are never logged; the audit trail records names, prefixes and counts, never a secret value |

## Found and fixed: webhooks could reach inside the network

A webhook URL is typed by a person, and the delivery result — status code and
error text — is shown back to them in the delivery list. Without a guard, that
is a way to make the server issue requests to its own loopback interface, to a
private range, or to a cloud metadata address such as `169.254.169.254`, and
read the answer out of the delivery record. That is server-side request forgery
with a readable channel.

Fixed in `modules/webhooks/service.py`: a URL whose host is a private, loopback,
link-local, reserved, multicast or unspecified address is refused, as is a name
that resolves to one, and the names `localhost`, `*.localhost` and `*.internal`.
The check runs at registration and again before every send, because a name can
resolve differently the second time. An unresolvable name is not refused at
registration, since a name that does not resolve on the server that registers it
may resolve where the app runs; at send time it simply fails and is recorded.

Covered by two tests: loopback, localhost, the metadata address and two private
ranges are all refused with the reason, and a public address is still accepted.

## Open, and why

- **The sign-in rate limit is per process.** `core/ratelimit.py` allows ten
  attempts per five minutes per address-and-email pair and answers 429 with a
  retry-after, and Argon2id caps one process at about five password checks a
  second (measured in `docs/LOAD_TEST.md`). The counters live in the process, so
  they reset on restart and are not shared between workers: enough for a
  single-process install, not enough for several. A shared store is the fix when
  the deployment grows.
- **`script-src 'unsafe-inline'`.** The pages are server-rendered HTML with
  small inline scripts, so the policy says so instead of pretending. Removing it
  means moving every inline handler into a file and adding a nonce; worth doing,
  not done.
- **The data module guards reads with `data.import`.** A read-scoped API key
  therefore cannot list datasets, and an integration that needs to would need a
  wider key. Splitting the permission touches every data route; it is named in
  `docs/API_KEYS.md` rather than quietly widened.
- **A data-source query can still call database functions.** The connector only
  allows SELECT and WITH, but a SELECT can call a function the database user is
  allowed to call. The mitigation is a least-privilege database user for the
  source, which is an operational instruction, not something the code can
  enforce for the operator.
- **No key expiry in the interface.** The column exists and an expired key is
  refused; nothing sets it yet.
- **No automatic retry of a failed webhook delivery**, and no dead-letter queue.
- **No per-key rate limit.**
- **Docker image build unverified** in this environment, and the repository
  token cannot read GitHub Actions runs, so a CI job that would catch a missing
  runtime dependency is written but not committed.

## How to re-check

```bash
.venv/bin/python -m pytest backend/tests/test_permissions.py backend/tests/test_api_auth.py \
  backend/tests/test_tenancy.py backend/tests/test_webhooks.py backend/tests/test_api_keys.py -q
```

Those five files cover the permission matrix, sign-in, cross-organisation
isolation, the webhook guard and key scoping.
