# QA master plan

An independent audit of DA.HEMA Intelligence against the brief pasted on
2026-12-25: full QA, automated testing and security audit, ending in an
evidence-based readiness judgement.

## Baseline recorded at Phase 0

| Fact | Value |
| --- | --- |
| Commit audited | `ee8d416` (86 commits) |
| Python | 3.10.12 |
| Framework | FastAPI, server-rendered HTML, no build step |
| Modules | identity, audit, data, analytics, optimization, decisions, reports, notifications, execution, alerts, delivery, webhooks |
| API surface | 94 paths, 112 operations, 19 tags |
| Pages | 23 rendered pages |
| Migrations | 22, one chain, one root |
| Test files | 51 |
| Runtime dependencies | 23, all free and open source |
| Databases | SQLite locally; PostgreSQL supported and unverified against a live server |
| Auth | bearer token plus session cookie, CSRF token per session, Argon2id passwords, 10 attempts per 5 minutes per address-and-email |
| Live deployment | `https://dahema-intelligence-production.up.railway.app/` — read-only check: `/health` 200 in 0.35 s, `/login` 200 in 0.46 s |

## Safety rules this audit runs under

1. The live deployment is read-only. No writes, no load tests, no scanners, no
   credential attempts against it. Two GET requests were made in Phase 0 and are
   recorded above; nothing further will be sent there without the owner's word.
2. Everything that writes runs against a throwaway database under `/tmp` and
   test accounts created for the purpose, never against production data.
3. No destructive SQL against anything but a copy. Migration tests run on a
   fresh database, never on one holding real rows.
4. No email is sent. The mail transport is unconfigured in every environment
   used here, and the code's own not-configured path is what gets tested.
5. No third-party system is touched. Webhook tests use a receiver started on
   this machine.
6. Credentials found in the code or configuration are reported, never quoted.

## Environments

| Environment | Purpose | Database |
| --- | --- | --- |
| Unit and API tests | the suite in `backend/tests`, one throwaway SQLite file per test | migrated from scratch |
| Interactive UI | uvicorn on `127.0.0.1:8061` with Chrome driven over the DevTools protocol | `/tmp/ui2.db` |
| Two-tenant fixtures | organisations A and B created through the API for isolation tests | `/tmp/qa-tenant.db` |
| Live deployment | read-only availability and header checks only | production, untouched |

Playwright is not installed and the brief says not to add unnecessary
dependencies. The browser work uses the Chrome DevTools protocol directly,
which is what every page verification in this project has used so far. That is
recorded here so the choice is visible rather than assumed.

## Status vocabulary

| Status | Meaning |
| --- | --- |
| PASS | executed, and the expected result was observed |
| FAIL | executed, and the expected result was not observed |
| BLOCKED | could not be executed here, with the reason recorded |
| SKIPPED | deliberately not executed, with the reason recorded |
| NOT IMPLEMENTED | the feature does not exist in this build |
| PLANNED | in the plan, not yet executed |

A test is never PASS because it was not run. Nothing is marked PASS on the
strength of a scanner reporting nothing.

## Severity scale

| Severity | Definition |
| --- | --- |
| CRITICAL | data exposure, cross-tenant access, authentication bypass, data loss |
| HIGH | a core workflow broken, privilege escalation, a major feature failing |
| MEDIUM | wrong calculation, secondary feature broken, serious interface defect |
| LOW | cosmetic defect, inconsistent wording, minor usability problem |

## Phases

| Phase | What | Method | Evidence |
| --- | --- | --- | --- |
| 0 | Inspection and baseline | read the tree, count the surface, record the environment | this document, `TEST_CASES.md` |
| 1 | Static analysis | compile checks, unused imports, bare excepts, TODO markers, dependency audit | `FUNCTIONAL_TEST_REPORT.md` section |
| 2 | Backend and API | the existing suite plus new negative-path tests for every documented endpoint group | `API_TEST_REPORT.md`, junit XML |
| 3 | Database integrity | constraints, foreign keys, unique and null rules, transaction rollback, migration chain up and down | `REGRESSION_TEST_REPORT.md` |
| 4 | Authentication and authorisation | sign-in paths, lockout, session expiry, permission matrix per role | `SECURITY_TEST_REPORT.md` |
| 5 | Multi-tenant isolation | two organisations, every resource type, read and write and delete attempts across the boundary | `SECURITY_TEST_REPORT.md` |
| 6 | Frontend | every page in Chrome, both languages, three widths, console errors, broken controls | `UX_TEST_REPORT.md`, screenshots |
| 7 | Security assessment | OWASP-style review, headers, CORS, injection, uploads, SSRF, error leakage | `SECURITY_TEST_REPORT.md` |
| 8 | Performance | the load test in `scripts/load_test.py` against a local instance only | `PERFORMANCE_TEST_REPORT.md` |
| 9 | Regression | the whole suite after every fix, with the before and after counts | `REGRESSION_TEST_REPORT.md` |
| 10 | Final report | counts, findings, gates, roadmap | `FINAL_QA_REPORT.md` |

## Quality gates

The application is not called production-ready unless all of these hold:

- 0 CRITICAL findings open.
- 0 HIGH findings open, or each accepted in writing with a mitigation.
- 0 CRITICAL functional defects.
- Core workflows pass: import, profile, analyse, forecast, optimise, decide,
  approve, execute, report, deliver.
- Tenant isolation tests pass.
- Authentication and authorisation tests pass.
- Database integrity checks pass.
- The regression suite passes with no unreported failure.
- A deployment smoke test passes.

If a gate fails, the report says so and says which gate.

## What this audit cannot establish here

- Behaviour under PostgreSQL: no server is available in this environment
  (`docs/POSTGRES.md`), so every database result is SQLite.
- The container image: no Docker here, so the image build is unverified.
- The deployed site's own behaviour beyond availability and headers, because
  the owner's credentials for it are not in this environment and the brief
  forbids bypassing authentication. Anything needing a signed-in session against
  production is BLOCKED, not guessed.
- Real mail delivery: no transport is configured, and sending is not authorised.

These are stated in the final report as limitations, not as passes.
