# Reporting and exports

A report is a set of figures frozen at the moment it was generated. It is stored
in the `reports` table with the whole payload, so opening or downloading it later
returns the same numbers even if the dataset has changed since. That is the
difference between a report and a live dashboard, and it is deliberate.

## What a report contains

- The dataset name and the source file it came from.
- The period (or "all data"), and the previous-period comparison when a period is set.
- Every KPI with its definition, its formula and the columns it used.
- The quality summary of the import that produced the rows: score, rows, missing cells, duplicates.
- The forecast for the next three months, with the model that was chosen and the note explaining that a forecast is a projection with a measured error. When the history is too short to score a model, the report says so instead of inventing a number.

## Endpoints

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/api/v1/reports` | Generate a report from a dataset and an optional period |
| GET | `/api/v1/reports` | List the caller's organisation's reports |
| GET | `/api/v1/reports/{id}` | One report |
| DELETE | `/api/v1/reports/{id}` | Delete a report |
| GET | `/api/v1/reports/{id}/download.csv` | Download the report as CSV |
| GET | `/api/v1/reports/{id}/download.xlsx` | Download the report as an Excel workbook (Summary, KPIs, Forecast) |

Generation and deletion need `data.import`; reading and downloading need
`analytics.read`. Every query is scoped to the caller's organisation, and a
report from another organisation is a 404, not a 403: the API does not confirm
that it exists.

## Exports outside reports

- `GET /api/v1/data/datasets/{id}/export/rows.csv` returns the cleaned rows with their stored column names.
- `GET /api/v1/data/datasets/{id}/export/kpis.csv` returns the KPI table with definitions and formulas.

Both are audited (`data.export.rows`, `data.export.kpis`), and so are report
generation, deletion and download (`report.generated`, `report.deleted`,
`report.downloaded`).

## The page

`/reports` generates a report, lists what is stored, and downloads either format
through the browser with the signed-in session. English and Arabic.

## What is not built

- Scheduled report delivery (email or a share link). Nothing is sent anywhere today.
- PDF output. Excel and CSV are real; PDF would need a rendering stack this build does not include.
- Report templates and section selection: every report has the same sections.
