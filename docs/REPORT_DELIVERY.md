# Scheduled report delivery

A schedule sends a stored report to a list of addresses on an interval.

## Making one

`POST /api/v1/report-schedules` with a `report_id`, `recipients`,
`interval_hours` and an optional `name`, and the caller needs `analytics.read`
in that organisation. The report must exist in the same organisation, at least
one recipient must contain `@`, and the interval is between one hour and thirty
days. The first run is one interval after the schedule is made.

`GET /api/v1/report-schedules` lists them with their next run, last run and
last status. `POST /api/v1/report-schedules/{id}/run-now` sends one immediately
without waiting. `GET .../deliveries` shows every attempt. `DELETE` removes the
schedule.

## What a run does

It renders the stored report to its PDF and sends it through whichever
transport this installation has, to each recipient, and records the outcome:

| Status | Meaning |
| --- | --- |
| `sent` | delivered over the configured transport |
| `not_configured` | no transport on this installation; recorded, and the report can be downloaded and sent by hand |
| `failed` | the transport refused it, with its reason |

The next run is computed from the moment the run happened, not from when it was
due. A worker that was stopped for a day therefore does not fire twenty-four
times to catch up; it fires once and moves on.

## The worker

`backend/app/core/worker.py` runs three things on one thread, each in its own
transaction: data source synchronisation, due report deliveries, and the KPI
alert sweep for every organisation. One failing never takes the others with it,
and each records what happened rather than retrying in a loop.

## What is not built

- Per-schedule time of day, weekdays only, or a cron expression: the interval
  is a number of hours.
- Attaching the CSV and XLSX as well as the PDF.
- A retry after a failed send. The failure is recorded; the next interval is
  the next attempt.
- Pausing a schedule without deleting it. The `is_active` column exists and the
  worker honours it, but nothing in the interface sets it yet.
