# Alerts

An alert is a KPI that measured at a level a person already set. There is no
second set of numbers: the sweep reads the KPI's own warning and critical
levels, through the same code the analytics page uses, so an alert can never
disagree with the figure on screen.

## What a sweep does

`POST /api/v1/alerts/sweep` walks every KPI in the organisation, measures it,
and raises an alert for each one at `warning` or `critical`.

- A breach that is already open for the same KPI at the same level is skipped,
  so the list stays a list of problems rather than a list of sweeps.
- Each alert notifies everyone whose role can approve a decision, through the
  same notification path decisions use, with the same `not_configured` fallback
  when the installation has no mail transport.
- The sweep writes an audit entry with how many KPIs it checked and raised.

`GET /api/v1/alerts/events` lists alerts newest first, optionally filtered with
`?state=open` or `?state=acknowledged`. `POST /api/v1/alerts/events/{id}/acknowledge`
records who dealt with it and when, and keeps the alert as history. Acknowledging
does not hide the problem: the next sweep raises it again if the KPI is still
breaching, because a second breach after someone looked is news.

## What is not built

- A schedule that sweeps on its own. The sweep runs when it is called, from the
  page or the API; wiring it to the worker belongs with scheduled delivery.
- Alerting on anything other than a KPI level: no data-quality score rule, no
  plain threshold on an arbitrary query.
- Escalation, silence windows, and per-person routing.
