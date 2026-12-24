# Testing Strategy - DA.HEMA Intelligence

**Status:** Phase 0 complete, Phase 1 in place. 110 tests exist and pass. The layers below describe what is covered now and what each later phase
must add.

## 1. Principles

- A test must be able to fail. A test that only checks that a file exists is not a test.
- Tests exercise real behaviour: real configuration objects, a real SQLite database, real HTTP requests through the app.
- No test depends on the development database or on network access.
- When a defect is found, the fix ships with a test that fails without it.

## 2. What Phase 0 covers

| Area | Tests | File |
| --- | --- | --- |
| Service identity and version consistency | 4 | `backend/tests/test_root.py` |
| Liveness, readiness, degraded readiness, missing engine | 5 | `backend/tests/test_health.py` |
| Error envelope for 404, 422 and 500 without leaking internals | 3 | `backend/tests/test_errors.py` |
| Request id generation, echo, propagation into errors | 3 | `backend/tests/test_request_id.py` |
| Configuration defaults, env override, invalid values rejected | 6 | `backend/tests/test_config.py` |
| Database round trip, file creation, failure reporting | 3 | `backend/tests/test_db.py` |
| Versioned metadata, OpenAPI schema, docs page | 4 | `backend/tests/test_api_meta.py` |

Total: **28 tests**, all passing (evidence in [PHASE_0_REPORT.md](PHASE_0_REPORT.md)).

## 2b. What the Phase 1 groundwork adds (48 more tests)

The database tests do not use `create_all()`: each one builds a database by
running the real Alembic migrations, so a broken migration fails the suite.

| Area | File |
| --- | --- |
| Migration upgrade, downgrade, head revision, foreign-key enforcement | `backend/tests/test_migrations.py` |
| Unique constraints, cascade, restrict and set-null behaviour, defaults | `backend/tests/test_schema_constraints.py` |
| Tenant scoping: missing, blank and malformed organisation; cross-tenant isolation; refusing to move another tenant's row | `backend/tests/test_tenancy.py` |
| Audit trail: required fields, append-only guard against UPDATE and DELETE, tenant scoping, newest first, survival of actor deletion | `backend/tests/test_audit_trail.py` |
| Password hashing: Argon2id, per-hash salt, wrong password, minimum length, corrupt hash | `backend/tests/test_passwords.py` |
| Permission catalogue and system roles: counts, idempotency, role contents | `backend/tests/test_seed_roles.py` |

## 2c. What Phase 1 adds on top (34 more tests)

| Area | File |
| --- | --- |
| Accounts, login, wrong password, disabled account, missing membership, token hashing, expiry, logout, revoke-all, suspended membership | `backend/tests/test_auth_service.py` |
| One test per system role against the permission matrix, plus the exact viewer set and the owner's full set | `backend/tests/test_permissions.py` |
| Login, me, logout, 401 and 403 over HTTP, and the refusal being persisted | `backend/tests/test_api_auth.py` |
| Phase 1 exit test: two organisations, four roles, cross-tenant isolation, refused actions recorded, complete audit trail | `backend/tests/test_phase1_exit.py` |

Total suite: **110 tests**, all passing.

Notable behaviours these tests pin down:

- `/health` keeps answering 200 while the database is broken, so a database outage does not cause a restart loop.
- `/health/ready` returns 503 and names the failing component.
- A 500 response carries a request id and never the exception text.

## 3. Test layers for later phases

| Layer | Purpose | Introduced |
| --- | --- | --- |
| Unit | Pure functions: KPI formulas, forecast metrics, solver wrappers | Phase 3 |
| Integration | Service layer against a real database | Phase 1 |
| API | Status codes and body shapes for every route | Phase 1 |
| Authorisation | Each role against each protected route | Phase 1 |
| Tenant isolation | Cross-tenant read and write attempts must fail | Phase 1 |
| Data quality | Import with known defects produces the expected rejection report | Phase 2 |
| Forecast evaluation | Holdout metrics against a naive baseline on a fixed dataset | Phase 4 |
| Optimisation | Feasible, infeasible and unbounded models return the right solver status | Phase 6 |
| Regression | Fixed defect scenarios replayed | Continuous |
| Frontend | Component and page tests | Phase 1 |
| End-to-end | Install, seed, log in, load data, approve a decision | Phase 8 |

## 4. How to run

```bash
python -m pytest -v
```

Optional coverage (installing `pytest-cov` is free and open source):

```bash
python -m pytest --cov=app --cov-report=term-missing
```

## 5. Continuous integration

`.github/workflows/ci.yml` runs the suite on Python 3.10, 3.11 and 3.12 on
GitHub's free tier. **Status: written, not yet executed** - the repository has
not been pushed yet, so no CI run exists.

## 6. Test data

Phase 0 uses throwaway SQLite files under pytest's `tmp_path`. From Phase 2 the
sample datasets in `sample_data/` are used, with a script that regenerates them
so results are reproducible.
