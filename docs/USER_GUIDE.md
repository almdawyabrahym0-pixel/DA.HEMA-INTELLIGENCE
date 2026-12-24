# User Guide - DA.HEMA Intelligence

**Version covered:** 0.1.0, current state at commit `dfbea7c`.
**Rule:** this guide describes only what the running product does. For the full
implemented-versus-planned matrix see [REPOSITORY_AUDIT.md](REPOSITORY_AUDIT.md).

## 1. What the product is for

DA.HEMA Intelligence is meant to answer one question for a business: given the data we already have,
what should we do next, and what happens if we are wrong? The finished product will produce decisions
rather than charts: a forecast that states its measured accuracy next to a naive baseline, an
optimisation result that states whether a feasible solution exists, a recommendation with its
assumptions and alternatives, an approval recorded against a named person, and an outcome compared
with what was expected.

That is the destination. The current build is the foundation those modules will stand on.

## 2. What works today

After installation you can:

- open the public site at `http://127.0.0.1:8000/` and switch it between English and Arabic;
- create your own account and organisation once, with `create-owner.bat` (double-click);
- sign in at `http://127.0.0.1:8000/login` and land on the application at `/app`;
- see your role, your organisation and your permission list on the application page;
- read the audit trail of your organisation: every sign-in, membership change and refused action,
  written by the server and impossible to edit or delete from the interface;
- change a forgotten password with `reset-password.bat`;
- check that the service is alive (`/health`) and that its database is reachable (`/health/ready`);
- read the API documentation at `/docs`, where every endpoint can be called with a real token.

## 3. What does not exist yet

Data import, profiling, cleaning, dashboards, KPIs, charts, forecasts, optimisation, decisions,
approvals, reports and notifications. The application page shows "No data" in its KPI cards on
purpose: there is no analytics module behind them, and the product does not display a number it
cannot compute.

Invitations are modelled in the database but there is no acceptance flow yet. Organisations are
created by the owner script, not from the interface.

## 4. How to start it

Follow [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md), section A for Windows: double-click
`start.bat` once (it creates the environment, migrates the database and seeds the reference data),
then double-click `create-owner.bat` to make your account, then open the browser at the address the
window prints.

## 5. How the product will be used (planned)

1. Sign in and choose an organisation.
2. Import data from Excel or CSV, read the quality report (missing values, duplicates, type
   problems) and accept the import only when it is clean enough.
3. Open the executive dashboard to see the KPIs that matter, each with its formula visible.
4. Open a decision: read the problem, the data, the objective, the constraints, the assumptions, the
   alternatives and the expected impact.
5. Approve, reject or ask for another scenario. The approval records who decided and when.
6. Return after the period to compare the outcome with the expectation.

## 6. Language

English is the default; Arabic is available from the button in the header and is a genuine
right-to-left layout, not translated text dropped into a left-to-right page. The choice is stored in
the browser and applies to the public site, the sign-in page and the application.

## 7. Getting help

Read the documents in `docs/`, starting with `REPOSITORY_AUDIT.md` for the current state, then the
API reference at `/docs` of a running instance. For a defect, include the `X-Request-ID` from the
response and the matching log line.
