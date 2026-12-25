# Changelog

Newest first. Every entry corresponds to a commit that is in the repository.


## 2026-12-25

- fix: the shell top bar wraps below 560 px, so the signed-in identity and the language switch are no longer clipped at mobile width (BUG-010), with a stylesheet guard test and a Chrome verification at 390 px
- found while verifying that fix: at 390 px the decisions page still scrolls sideways, scrollWidth 687 against a 390 viewport (BUG-011, open)
- QA Phase 6, partial: all fourteen pages answer in both languages, /decisions exercised in Chrome at desktop in English and Arabic and at 390 px with no console error, and BUG-010 found (the header clips at mobile width); the rest of the sweep is listed as owed in docs/testing/UX_TEST_REPORT.md
- QA Phases 4, 5 and 7: 16 tenant-isolation and role-matrix tests with no cross-tenant access found, and the OWASP-style pass written up in docs/testing/SECURITY_TEST_REPORT.md
- QA Phase 3: eight database integrity tests (cascades across decisions, notifications and schedules, rollback mid-write, not-null and foreign-key refusals) plus a 5000-row volume measurement, recorded in docs/testing/REGRESSION_TEST_REPORT.md
- QA Phase 2: 42 negative-path API tests covering anonymity, unknown and malformed ids, wrong-shaped bodies, missing methods and nine cross-organisation resource types, all passing, with the results in docs/testing/API_TEST_REPORT.md
- QA Phase 1: nine unused imports removed across seven modules, the static checks recorded in docs/testing/FUNCTIONAL_TEST_REPORT.md, and docs/testing/BUG_TRACKER.md opened with eight entries, six of them already fixed
- QA Phase 0: the baseline recorded, docs/testing/QA_MASTER_PLAN.md and docs/testing/TEST_CASES.md written with 92 cases, 60 of them already executed with their evidence named
- correction: docs/SECURITY_REVIEW.md said there was no sign-in rate limit; there is one (ten attempts per five minutes per address and email, 429 with retry-after, in-process only), and the document now says that instead
- backup and restore for the SQLite install (scripts/backup.py), verified by backing up the real development database, deleting rows, restoring, and getting every row back with the same schema version
- security: a webhook may no longer point at a loopback, private, link-local or metadata address, checked at registration and again before every send, because the delivery record would otherwise report what the server saw there
- docs/SECURITY_REVIEW.md: what was checked, the one finding that was fixed, and everything still open with the reason
- a dependency-free load test (scripts/load_test.py) with its measured results in docs/LOAD_TEST.md: read endpoints hold about 100-160 requests/s on one process while latency grows past 8 concurrent clients, and login is capped near 5/s by Argon2id on purpose
- PostgreSQL readiness proven offline: the whole migration chain renders as PostgreSQL DDL (docs/postgres-schema.sql, 831 lines), every table compiles under the PostgreSQL dialect, and no migration carries a SQLite-only construct
- fix: DAHEMA_DATABASE_URL now accepts the spellings platforms actually export, postgres:// and postgresql+psycopg2://, which were refused before
- an Integrations page: API keys and webhooks in one place, each secret shown once with a copy button, with delivery history per receiver
- scheduled report delivery: a stored report on an interval, sent through the configured transport, every attempt recorded, with the next run computed from when it ran
- the worker now runs three kinds of due work in one thread: source sync, report delivery and the KPI alert sweep
- webhooks: a receiver registered per organisation, fired on decision proposed, approved and rejected, signed with HMAC-SHA256, and every delivery recorded with what came back
- API keys: made once and shown once, stored as a hash, scoped read or write, revocable, usable as a bearer credential, and never able to approve a decision
- members page: roles change, members are suspended and reactivated, with the last-owner and self-change guards and every change audited
- a refused change now shows the API's own reason on the page instead of a generic sentence
- alerts from KPI levels: a sweep measures every KPI, raises only what is at warning or critical, does not repeat an open breach, and notifies the people who can act
- proposing a decision notifies everyone whose role can approve it; an undeliverable message keeps its text and downloads as a file
- an approved decision becomes a purchase order in two acts: preparing copies the approved lines and transmits nothing, confirming sends only with a configured transport and a supplier address
- decisions carry an owner, an execution state and an outcome: assign, start, complete with an outcome value or a note, and revisions that keep the value they replaced
- detection proposes decisions from the data itself: an item under its reorder point, duplicate rows, an empty column; it never approves and never duplicates an open proposal
- `ae7d4a8` one navigation component and one state component for every page; the executive page's error box had been rendering with no colour because its class was never defined
- `bf7038b` per-user interface preferences: language, timezone, date format and currency label, saved on /settings and adopted by every page
- `5abeff9` detect a hosted run from the platform itself: production settings, secure cookies and absolute links with no variables set
- `6b89bea` one database resolver, a start script that stops instead of serving an unmigrated schema, and a start-up schema check
- `ac64c4d` deploy on a container host with zero configuration: Dockerfile, volume-aware defaults, persisted secret, proxy headers, first-run setup page, PDF wording fixes

## 2026-12-24

- `2e94d5d` customer guides in the repository, English and Egyptian Arabic
- `ff36c8c` user guides in the repository, English and Egyptian Arabic
- `2a2cbe3` a clean-install smoke script and a CI job that starts the server, so a missing runtime dependency cannot ship again
- `6a4d567` fix: python-multipart was missing from requirements, so a clean install could not start; add a start-up check that refuses to boot without it
- `7159c53` email action reports the unconfigured state plainly and hands over the .eml
- `b69bab0` SMTP sending behind config, unset by default; email action with .eml fallback
- `90728a5` report email file: a complete .eml with the PDF attached, sent by a person not by the app
- `e481ef2` PDF writer: a real file written by code, wired to reports as download.pdf
- `ba7313c` optimisation with a dependency-free simplex, decision records with approvals, /decisions page
- `26a0920` invitations: hashed one-time tokens, acceptance page, membership on accept
- `cf4f948` sessions in an httpOnly cookie with a CSRF token on every state-changing request
- `f6f7bd8` reports table: readable column spacing at narrow widths
- `ef8aee0` reporting and exports: frozen reports, CSV and Excel downloads, login rate limiting
- `66798fd` feat: close the data gaps, add analytics drill-down, saved views and forecasting
- `e4a8746` feat(analytics): saved views per organisation
- `4b2383c` feat(analytics): executive dashboard page
- `98e2eb8` feat(analytics): drill down from a KPI to the rows behind it
- `44d04fe` feat(analytics): gross profit and gross margin KPIs
- `a7e9343` feat(analytics): KPI layer with definitions, period filter and comparison
- `b505d73` feat(data): column operations, worksheet choice and import history
- `c7cf538` feat(web): render coded issues as sentences in the page language
- `2f3563d` feat(data): issues carry a code and params so they can be localised
- `72ac2bf` feat(data): cleaning rules that remove rows and re-profile
- `5c8f507` docs: record the Arabic limitation in the data module
- `ca3a086` docs: data management module guide, status and changelog
- `65e71b1` feat(web): drag and drop upload, quality report and dashboard in the app
- `888491b` feat(data): upload, profile, detail and dashboard endpoints
- `f4539c8` docs: record Module 02 progress in STATUS
- `85d0e72` feat(data): read and profile uploaded CSV and XLSX files
- `074637d` feat(data): Module 02 schema for datasets, columns, import runs and issues
- `fcdb159` docs: bring the five stale documents in line with the code
- `dfbea7c` docs: stage review with evidence for the landing revision and audit
- `660d831` docs: repository audit, SQLite decision, website folder labelled
- `67931ae` feat(web): rework the landing page after the design review
- `e22ed58` feat: serve a real website from the API, no build step
- `ecd70bb` fix: give the auth, audit and meta routes real response models
- `70fa92e` feat: add password reset and report the database path
- `e32c507` feat: declare the bearer scheme so Swagger shows an Authorize button
- `6704e58` feat: add the owner bootstrap and the Next.js website source
- `50874d1` feat: add login, logout, sessions and permission enforcement
- `2ddc775` ci: add the backend test workflow
- `60f2b1e` feat: add the identity, tenancy and audit schema with migrations
- `d688143` chore: add the local docker compose stack
- `95db093` docs: add the phase 0 documentation set
- `1562abb` test: cover the api, configuration, error envelope and database probe
- `799e989` feat: add FastAPI service with health probes
- `373612e` chore: initialize project foundation
