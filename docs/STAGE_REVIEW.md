# Stage review - landing page revision and repository audit

Reviewed: 2026-12-24. Range: `e22ed58..660d831` (two commits). Author of the changes: this build
session. Method: every claim below was produced by a command run against this repository in this
session; the command output is quoted, not summarised from memory.

## 1. Integrity of every modified file

Working tree at review time: clean (`git status --porcelain` printed nothing).

| File | Size | SHA-256 (first 16) |
| --- | --- | --- |
| `README.md` | 7,068 bytes | `590aa950bc344ca4` |
| `STATUS.md` | 4,281 bytes | `174baa77d4ff5d6d` |
| `backend/app/web/assets/i18n.js` | 23,681 bytes | `fe45c55333b8156c` |
| `backend/app/web/assets/preview-app.png` | 94,346 bytes | `c43e3914231d2922` |
| `backend/app/web/assets/preview-hero.png` | 81,903 bytes | `6577b9b78beb9280` |
| `backend/app/web/assets/styles.css` | 12,322 bytes | `3b38dc17420bab76` |
| `backend/app/web/index.html` | 15,251 bytes | `cc816c370970aa92` |
| `docs/REPOSITORY_AUDIT.md` | 11,654 bytes | `bd1b894272490ac5` |
| `website/README.md` | 573 bytes | `6280ce09224ef2dc` |

Commit `67931ae` - landing page revision: 5 files, 314 insertions, 64 deletions.
Commit `660d831` - audit and documentation: 4 files, 221 insertions.
Nothing outside this list was touched. No existing test file, migration, route or service was
modified by either commit, so no behaviour outside the web assets and documentation changed.

## 2. Test suite

Command: `.venv/bin/python -m pytest backend/tests -q -p no:cacheprovider` (Python 3.10, SQLite).

- Progress output: `........................................................................ [ 61%]  ..............................................                           [100%]`
- Tests passed in the run, counted from the progress output: **118** (one per test), no `F` and no `E` characters (0 found) in the
  progress output, process exit code **0**.
- This matches the 118 tests present before the change; no test was added, removed or skipped by
  these commits.

Environment note, stated plainly: this test runner does not print pytest's trailing
`N passed in Xs` line, so the count above is derived from the progress output and cross-checked
against the collected test functions in `backend/tests` (118 at this commit). The run completed in
about 45 seconds.

## 3. Regressions

- No test regressed: the suite is green at `660d831` exactly as it was at `e22ed58`.
- No file outside `backend/app/web/`, `docs/`, `website/README.md`, `README.md` and `STATUS.md` was
  changed, so no API, model, migration or service behaviour could have shifted.
- The web pages were re-rendered after the change and inspected: home (English), home (Arabic,
  right-to-left), login, and the signed-in application. All four render.

## 4. Database and migrations, including a fresh install

Performed on an empty file, `/tmp/fresh.db`, in this order (the same order `start.bat` uses):

1. `alembic upgrade head` on the empty database - succeeded, revision `bfeabdab24a7` applied.
2. Tables created: **12** (`alembic_version` plus the 11 application tables:
   `audit_logs, branches, departments, invitations, memberships, organizations, permissions,
   role_permissions, roles, sessions, users`).
3. `scripts/seed_reference_data.py` - printed `role grants created: 68`, 16 permissions and 7 roles
   (`owner, administrator, executive, manager, analyst, operational_user, viewer`).
4. `scripts/create_owner.py --email ... --org ... --password-stdin` - created 1 user, 1
   organisation, 1 membership.
5. Counts read back from the fresh file: users 1, organizations 1, roles 7, permissions 16,
   memberships 1, audit_logs 4.

`start.bat` runs migration and seeding before starting the server, in that order, which is why a
fresh install works with two double-clicks. Verified in the file: line 66 `alembic upgrade head`,
line 68 `seed_reference_data.py`, line 80 `uvicorn`.

One finding worth recording: `create_owner.py` run against a database that has been migrated but
not seeded stops with a clear message (`system role 'owner' is not seeded; run
scripts/seed_reference_data.py`) and changes nothing. That is the correct failure, and
`create-owner.bat` already tells the user to run `start.bat` first.

## 5. Permissions and organisation isolation

- On the fresh database: `GET /api/v1/auth/me` with a real login token returned the principal with
  `role: owner` and the full permission list (16 codes). `GET /api/v1/audit` returned **200** with
  that token and **401** without any token.
- The audit list came back with the login already recorded (`action: auth.login`,
  `payload: {"role": "owner"}`), which shows the write path and the read path both work on a fresh
  install.
- Isolation and permission enforcement are covered by tests that ran green in the suite above:
  `test_tenancy.py` (10 tests, cross-tenant read attempts), `test_permissions.py`,
  `test_phase1_exit.py` (6 tests, two organisations in one database), `test_audit_trail.py`
  (7 tests, including that audit rows refuse update and delete), `test_schema_constraints.py`
  (11 tests, uniqueness and foreign keys).

## 6. Documentation

- New `docs/REPOSITORY_AUDIT.md`: inventory, architecture, schema, endpoint inventory, front end,
  security assessment with the gaps named, test results, technical debt, implemented-versus-planned
  matrix, prioritized roadmap.
- `README.md`: SQLite recorded as the settled database, PostgreSQL as a future migration path only,
  pointer to the audit.
- `STATUS.md`: audit and landing page revision recorded.
- `website/README.md`: states that the Next.js copy is not the running application, is not built and
  is not part of the install path.
- Not yet corrected: `CHANGELOG.md`, `PHASE_0_REPORT.md`, `SYSTEM_ARCHITECTURE.md`,
  `MODULE_SPECIFICATIONS.md`, `USER_GUIDE.md` still carry older wording. This is recorded as debt in
  the audit (section H, item 4) and is the next documentation task, before Module 02's docs are
  added. It is a real gap, not a finished item.

## 7. Functions that work versus decoration

Working, exercised in this session:

- Health and readiness probes (200 on a live server).
- Login, session token, `/me`, logout, audit list - driven over HTTP with a real account.
- Fresh install: migrate, seed, create owner, sign in.
- The served pages: home, login, application shell, English and Arabic right-to-left.

Present but not functional, and labelled as such in the interface:

- The KPI cards on the application page say "No data". They are placeholders for the analytics
  module, which does not exist.
- The pricing plans are presentational. There is no billing system, no payment provider, and no
  price is charged; the buttons say "Not available yet".
- The industry grid is marketing copy, not a configured industry pack.
- The FAQ answers describe the intended behaviour of modules that are not built, and say so.

Nothing in the interface displays a number, a chart, a customer, or a testimonial that was not
produced by the running system. There is no fabricated proof anywhere on the site.
