# API documentation

47 routes, generated from the running application's OpenAPI document on 2026-12-25. The live document is at `/docs` (Swagger UI) and `/openapi.json`.

Every endpoint is under `/api/v1` except `/health`. Authentication is a bearer token from `POST /api/v1/auth/login`, or the session cookie the browser receives.

| Method | Path | Purpose | Tag |
| --- | --- | --- | --- |
| GET | `/api/v1/audit` | Newest audit records for the caller's organisation | audit |
| POST | `/api/v1/auth/login` | Exchange credentials for a session token | auth |
| POST | `/api/v1/auth/logout` | Revoke the current session | auth |
| GET | `/api/v1/auth/me` | Who the current token belongs to | auth |
| POST | `/api/v1/data/datasets` | Upload a CSV, XLSX or JSON file, profile it and keep the import record | data |
| GET | `/api/v1/data/datasets` | Datasets in the caller's organisation, newest first | data |
| GET | `/api/v1/data/datasets/{dataset_id}` | One dataset with its column profile and its issue list | data |
| GET | `/api/v1/data/datasets/{dataset_id}/analytics` | KPIs with their definition, formula and columns, plus a period comparison | data |
| POST | `/api/v1/data/datasets/{dataset_id}/clean` | Apply a cleaning rule to a dataset and re-profile it | data |
| POST | `/api/v1/data/datasets/{dataset_id}/columns` | Rename, drop or retype one column | data |
| GET | `/api/v1/data/datasets/{dataset_id}/dashboard` | KPIs and series computed from the imported rows | data |
| GET | `/api/v1/data/datasets/{dataset_id}/export/kpis.csv` | Download the KPI table as CSV, with definitions and formulas | data |
| GET | `/api/v1/data/datasets/{dataset_id}/export/rows.csv` | Download the cleaned rows as CSV | data |
| GET | `/api/v1/data/datasets/{dataset_id}/forecast` | Monthly forecast with every model scored on a holdout window | data |
| POST | `/api/v1/data/datasets/{dataset_id}/mapping` | Map the dataset's columns onto business roles | data |
| GET | `/api/v1/data/datasets/{dataset_id}/rows` | The rows behind a KPI, paginated and period filtered | data |
| GET | `/api/v1/data/datasets/{dataset_id}/runs` | Every import and cleaning run for a dataset, newest first | data |
| POST | `/api/v1/data/sheets` | List the worksheets of an XLSX file before importing it | data |
| GET | `/api/v1/data/views` | Saved views for the caller's organisation | data |
| POST | `/api/v1/data/views` | Save a named dataset and period | data |
| DELETE | `/api/v1/data/views/{view_id}` | Delete a saved view | data |
| POST | `/api/v1/decisions` | Propose a decision | decisions |
| GET | `/api/v1/decisions` | Decisions in the caller's organisation | decisions |
| GET | `/api/v1/decisions/{decision_id}` | One decision with its evidence | decisions |
| POST | `/api/v1/decisions/{decision_id}/approve` | Approve a proposed decision | decisions |
| POST | `/api/v1/decisions/{decision_id}/reject` | Reject a proposed decision | decisions |
| POST | `/api/v1/decisions/{decision_id}/assign` | Name the person accountable | decisions |
| POST | `/api/v1/decisions/{decision_id}/start` | Move an approved decision into execution | decisions |
| POST | `/api/v1/decisions/{decision_id}/complete` | Close it with a measured outcome | decisions |
| POST | `/api/v1/decisions/{decision_id}/revise` | Change a proposal, recording what it was | decisions |
| GET | `/api/v1/decisions/{decision_id}/revisions` | Every recorded change to a proposal | decisions |
| GET | `/api/v1/identity` | Service identity | meta |
| GET | `/api/v1/invitations` | Pending invitations for the caller's organisation | invitations |
| POST | `/api/v1/invitations` | Invite someone to the organisation | invitations |
| DELETE | `/api/v1/invitations/{invitation_id}` | Revoke an invitation | invitations |
| POST | `/api/v1/invitations/{token}/accept` | Accept an invitation and sign in (public) | invitations |
| GET | `/api/v1/invitations/{token}/preview` | What the acceptance page may show (public) | invitations |
| GET | `/api/v1/data/quality` | Quality history and issue categories for every dataset | data |
| POST | `/api/v1/analytics/query` | Run a grouped aggregation over a dataset | analytics |
| POST | `/api/v1/analytics/scatter` | Two numeric columns as points, one per row | analytics |
| GET | `/api/v1/analytics/forecasts` | The forecast model registry: every fit recorded | analytics |
| POST | `/api/v1/optimize/reorder` | Reorder point and safety stock per item, with the formulas | optimisation |
| GET | `/api/v1/optimize/scenarios` | Saved scenarios in the caller's organisation | optimisation |
| POST | `/api/v1/optimize/scenarios` | Save a set of assumptions | optimisation |
| GET | `/api/v1/optimize/scenarios/compare` | Two scenarios recomputed and compared | optimisation |
| DELETE | `/api/v1/optimize/scenarios/{scenario_id}` | Delete a scenario | optimisation |
| GET | `/api/v1/analytics/queries` | Saved queries in the caller's organisation | analytics |
| POST | `/api/v1/analytics/queries` | Save a query, with its columns checked now | analytics |
| POST | `/api/v1/analytics/queries/{query_id}/run` | Run a saved query | analytics |
| DELETE | `/api/v1/analytics/queries/{query_id}` | Delete a saved query | analytics || GET | `/api/v1/analytics/kpis` | KPIs with their measured value and computed status | analytics |
| POST | `/api/v1/analytics/kpis` | Define a KPI with a target, owner, department and levels | analytics |
| PATCH | `/api/v1/analytics/kpis/{kpi_id}` | Change a KPI, recording a new version | analytics |
| GET | `/api/v1/analytics/kpis/{kpi_id}/versions` | Every recorded version of a KPI | analytics |
| DELETE | `/api/v1/analytics/kpis/{kpi_id}` | Delete a KPI | analytics |
| GET | `/api/v1/data/sources` | Database sources this organisation reads from | sources |
| POST | `/api/v1/data/sources` | Register a source; the password is stored encrypted and never returned | sources |
| DELETE | `/api/v1/data/sources/{source_id}` | Remove a source | sources |
| POST | `/api/v1/data/sources/{source_id}/test` | Open a connection and record the result | sources |
| POST | `/api/v1/data/sources/{source_id}/pull` | Read rows from a source into a new dataset | sources |
| GET | `/api/v1/data/sync` | Scheduled reads of a source into a dataset | sync |
| POST | `/api/v1/data/sync` | Read once now and repeat on a clock | sync |
| DELETE | `/api/v1/data/sync/{schedule_id}` | Remove a schedule | sync |
| POST | `/api/v1/data/sync/{schedule_id}/run` | Run one schedule now | sync |
| POST | `/api/v1/data/datasets/{dataset_id}/reimport` | Import a new file over an existing dataset, keeping its runs | data |
| POST | `/api/v1/data/datasets/{dataset_id}/corrections` | Propose a correction; it is applied only when approved on /decisions | data |
| GET | `/api/v1/meta` | Build and capability metadata | meta |
| GET | `/api/v1/me/preferences` | The caller's own interface preferences | preferences |
| PUT | `/api/v1/me/preferences` | Change the caller's own interface preferences | preferences |
| POST | `/api/v1/optimize` | Maximise margin subject to a budget and a storage limit | optimisation |
| POST | `/api/v1/reports` | Generate a report and keep its figures | reports |
| GET | `/api/v1/reports` | Reports in the caller's organisation | reports |
| GET | `/api/v1/reports/{report_id}` | One report, with its frozen figures | reports |
| DELETE | `/api/v1/reports/{report_id}` | Delete a report | reports |
| GET | `/api/v1/reports/{report_id}/download.csv` | Download a report as CSV | reports |
| GET | `/api/v1/reports/{report_id}/download.pdf` | Download a report as PDF | reports |
| GET | `/api/v1/reports/{report_id}/download.xlsx` | Download a report as Excel | reports |
| GET | `/api/v1/reports/{report_id}/email.eml` | Download the report as a ready-to-send email file | reports |
| POST | `/api/v1/reports/{report_id}/send` | Email a report, if SMTP is configured | reports |
| GET | `/api/v1/setup` | Is this installation still waiting for its first account? | setup |
| POST | `/api/v1/setup` | Create the first owner account | setup |
| GET | `/health` | Liveness probe | health |
| GET | `/health/ready` | Readiness probe | health |

## Conventions

- Errors return `{"error": {"code", "message", "request_id"}}` with the matching HTTP status.
- Every request carries a request id, returned in the response headers and in error bodies, and logged.
- Tenant scope comes from the session, never from a client-supplied identifier.
- Permission failures are 403; a resource in another organisation is 404.
- Pagination uses `limit` and `offset` where a list can grow.

