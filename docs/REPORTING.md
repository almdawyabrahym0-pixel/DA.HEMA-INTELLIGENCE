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
| POST | `/api/v1/reports` | Generate a report from a dataset, an optional period and an optional list of sections |
| GET | `/api/v1/reports` | List the caller's organisation's reports |
| GET | `/api/v1/reports/{id}` | One report |
| DELETE | `/api/v1/reports/{id}` | Delete a report |
| GET | `/api/v1/reports/{id}/download.csv` | Download the report as CSV |
| GET | `/api/v1/reports/{id}/download.xlsx` | Download the report as an Excel workbook (Summary, KPIs, Forecast) |
| GET | `/api/v1/reports/{id}/download.pdf` | Download the report as a PDF, written by this project's own PDF writer |
| GET | `/api/v1/reports/{id}/email.eml?to=&sender=` | Download the report as a ready-to-send email file, PDF attached |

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

## Choosing what goes in it

A report is not all-or-nothing. `POST /api/v1/reports` takes `sections`, any of:

| Section | What it adds |
| --- | --- |
| `kpis` | every figure with its definition, formula and the columns behind it |
| `forecast` | the projection, the model that won and the error it was scored on |
| `quality` | the quality summary of the import that produced the rows |

Omit it and all three are written. The header - dataset, source file, period,
when the report was generated - is always written: a page of numbers with no
provenance is not a report. The choice is stored with the report, so a PDF
downloaded a month later is the same partial report, and an unknown section name
is refused with the list of the ones that exist.

## Scheduled delivery

`POST /api/v1/report-schedules` stores a schedule (a report, its recipients and
an interval) and `GET /api/v1/report-schedules` lists them. The worker sends the
stored report on its interval; `POST
/api/v1/report-schedules/{id}/run-now` sends one immediately and
`GET /api/v1/report-schedules/{id}/deliveries` lists every attempt with its
status. What is sent is the report as it was generated, never a fresh query.

## What is not built

- A share link for a report. Delivery is by mail, or by the `.eml` file.
- Report templates beyond the section choice: the wording of each section is the
  same for every report.
- A retention policy. Reports are kept until someone deletes one.

## The PDF

The PDF is written by `backend/app/modules/reports/pdf.py`, not by a library and
not by printing a page: it emits the file format itself (catalogue, pages,
Helvetica base-14 font, uncompressed content streams, cross-reference table,
trailer with byte offsets). It carries the dataset, the source file, the period,
the quality summary, every figure with its definition and formula, and the
forecast with its measured error and its note. A figure whose input was missing
is printed as "Not available", never as zero.

Limits, stated plainly: text only, no charts, no images, no embedded fonts, and
characters outside WinAnsi are printed as "?". A very long report runs to more
pages, which the writer handles, with "Page n of m" in the footer.

## Sending

Sending is available only when SMTP settings exist in `.env`; with none set, the
send action refuses and offers the `.eml` file. The settings and the tests are in
[EMAIL.md](EMAIL.md).

## The email file

`GET /api/v1/reports/{id}/email.eml?to=someone@example.com` returns a complete
RFC 822 message: subject, the summary and the key figures in the body, the
forecast note, and the PDF attached. Opening it in any mail client puts it in
the outbox, addressed and ready; sending is then a person's action, not the
application's.

This is deliberate. The application has no mail server and no credential to one,
and inventing either would mean either storing a secret in the repository or
sending from an identity the product does not own. If SMTP settings are provided
later, `to_eml` is the natural place to hand the same message to `smtplib`.
