# User Guide - DA.HEMA Intelligence

**Version covered:** 0.1.0 (Phase 0 foundation).

## 1. What the product is for

DA.HEMA Intelligence is meant to answer one question for a business: given the
data we already have, what should we do next, and what happens if we are wrong?

It does that by producing decisions rather than charts:

- a forecast that states its measured accuracy next to a simple baseline;
- an optimisation result that states whether a feasible solution exists;
- a recommendation with its data, assumptions, alternatives and expected
  financial impact;
- an approval recorded against a named person;
- an outcome compared with what was expected.

## 2. What exists today

Only the foundation. After installation you can:

- open the service and see its identity (`/`);
- check that it is alive (`/health`) and that its database is reachable (`/health/ready`);
- read the API documentation (`/docs`);
- read what is implemented and what is planned (`/api/v1/meta`).

## 3. What does not exist yet

Everything a business user would actually use: accounts, organisations,
dashboards, data import, forecasts, optimisation, decisions, approvals, and the
website. None of it is built. Any document or message that suggests otherwise is
wrong.

## 4. How to start it

Follow [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md), section A for Windows.

## 5. How the product will be used (planned)

1. Sign in and choose an organisation.
2. Import data from Excel, CSV or a database connection; review the quality report before accepting it.
3. Open the executive dashboard to see the KPIs that matter, with their formulas visible.
4. Open a decision: read the problem, the data, the objective, the constraints, the assumptions, the alternatives and the expected impact.
5. Approve, reject or ask for a different scenario. The approval records who decided and when.
6. Return after the period to compare the outcome with the expectation.

## 6. Language

Arabic (RTL) and English are both required by the charter. The interface does not
exist yet; the requirement is recorded in the charter and the roadmap.

## 7. Getting help

Read the documents in `docs/`, then the API reference at `/docs` of a running
instance. For a defect, include the `X-Request-ID` from the response and the
matching log line.
