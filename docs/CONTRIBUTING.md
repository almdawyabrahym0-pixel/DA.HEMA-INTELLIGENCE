# Contributing - DA.HEMA Intelligence

## 1. Before you change anything

- Read [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) for the boundaries and [DEVELOPMENT_ROADMAP.md](DEVELOPMENT_ROADMAP.md) for what is in scope now.
- Do not start a later phase's work while the current phase milestone is incomplete.
- No paid dependency, no paid API, no trial-only service. If a change needs one, it is out of scope.

## 2. Workflow

1. Create a branch: `feat/short-description`, `fix/short-description` or `docs/short-description`.
2. Make the change in the smallest sensible increment.
3. Add or update tests that fail without the change.
4. Run `python -m pytest -v` and make sure everything passes.
5. Update the documentation status for anything you changed.
6. Commit with a meaningful message (see below).
7. Open a pull request describing what changed, how it was verified, and what is still open.

## 3. Commit messages

```
feat: add organisation membership model
fix: reject cross-tenant read in inventory service
docs: record solver status contract
test: cover infeasible optimisation model
chore: pin dependency versions
```

The subject is imperative, lower case after the type, and describes the change,
not the file.

## 4. Code standards

- Python 3.10+, type hints on public functions.
- One module owns one concern. A module never imports another module's models.
- Configuration from the environment only; no secret in code, tests or logs.
- Money in `Decimal` / `NUMERIC`, never `float`.
- Errors use the shared envelope; no route returns a bare string.
- Comments explain why, not what.

## 5. Tests

- A test that cannot fail is not accepted.
- Every route change needs an API test.
- Every authorisation or tenancy rule needs a test that attempts the forbidden action.
- Never skip, xfail or delete a failing test to make a build green.

## 6. Documentation

Every document states status using: **Planned**, **In development**,
**Implemented**, **Tested**, **Production ready**. Do not mark anything as
tested unless the test output is in the repository history or the phase report.

## 7. Security

Do not open a public issue for a security defect; report it privately to the
maintainer. Never commit credentials, tokens, keys or customer data. If a secret
is committed by accident, rotate it first, then clean the history.
