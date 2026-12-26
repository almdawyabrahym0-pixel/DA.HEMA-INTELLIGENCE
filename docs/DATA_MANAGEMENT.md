# Module 02 - Data management

Status: **working end to end.** Upload, profiling, the quality report, column mapping, the
computed revenue helper, missing-value filling, row-level cleaning proposals and a dashboard
computed from the imported rows all work against the running app. What is still missing is listed
at the end: multi-sheet selection and per-row manual editing.

## What a user does

1. Open the application at `/app` after signing in.
2. Drop a `.csv` or `.xlsx` file on the import panel, or click it to choose a file.
3. Read the quality report: rows, columns, detected type per column, missing cells, duplicate rows,
   sample values, and a plain-language list of problems.
4. Read the dashboard: KPI cards and charts computed from the rows that were actually imported.

## What happens to the file

| Step | Behaviour |
| --- | --- |
| Size check | Refused above 25 MB before anything is read |
| Shape check | Refused above 200,000 rows or 200 columns |
| Format check | Only `.csv`, `.txt` and `.xlsx`. A legacy `.xls` is refused with a message that says to save as `.xlsx` |
| CSV parsing | Standard library `csv`: encoding fallback (utf-8-sig, utf-8, cp1252, latin-1), delimiter sniffing for comma, semicolon, tab and pipe, blank rows dropped, duplicate header names made unique |
| Excel parsing | `openpyxl` opened with `data_only=True`: the value Excel cached for the cell is read. A formula is never evaluated, and a formula cell with no cached value is reported as a missing value rather than guessed |
| Storage | The profile, the column list, the import record and up to 50,000 rows are stored. If a file is larger than that, the report says how many rows were kept |
| Nothing is executed | No macro, formula, script or external reference in an uploaded file is run. Files are read as data only |

## Quality score

The score starts at 100 and subtracts, with caps:

- missing cells as a share of all cells, up to 60 points;
- duplicate rows as a share of rows, up to 25 points;
- columns detected as mixed type as a share of columns, up to 15 points.

A file with a header and no data rows scores 0 and says why. The score is a summary, not a verdict:
the issue list next to it is what a user acts on.

## Detected types

`integer`, `number`, `date`, `boolean`, `text`, `empty`, `mixed`. A column is numeric only if every
non-empty value parses as a number; one text cell makes it `mixed`, because guessing from a majority
would silently corrupt the column. Integer and decimal values in the same column report `number`.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/data/datasets` | Multipart upload (`file`, optional `name`). Returns 201 with the profile |
| GET | `/api/v1/data/datasets` | Datasets in the caller's organisation, newest first |
| GET | `/api/v1/data/datasets/{id}` | One dataset with its column profile and issue list |
| POST | `/api/v1/data/datasets/{id}/clean` | Apply a cleaning rule and re-profile |
| POST | `/api/v1/data/datasets/{id}/columns` | Rename, drop or retype one column |
| GET | `/api/v1/data/datasets/{id}/runs` | Import and cleaning history |
| POST | `/api/v1/data/sheets` | List the worksheets of an XLSX before importing |
| GET | `/api/v1/data/datasets/{id}/dashboard` | KPIs and series computed from the stored rows |
| GET | `/api/v1/data/datasets/{id}/analytics` | KPI catalogue with definitions, formulas and a period comparison |
| GET | `/api/v1/data/datasets/{id}/rows` | The rows behind a KPI, paginated |
| POST/GET/DELETE | `/api/v1/data/views` | Saved dataset and period combinations per organisation |

All four require a bearer token and the `data.import` permission, and every query is scoped to the
caller's organisation in the service layer. A dataset from another organisation returns 404, not 403,
so its existence is not disclosed.

## Database

Two migrations:

- `f152ba35d929` - `datasets`, `dataset_columns`, `import_runs`, `import_issues`;
- `8195ca604040` - `dataset_rows`, the accepted rows the dashboard aggregates.

Every table is tenant owned through `organization_id`. Upgrade and downgrade were both run against
an empty database, and downgrading to base leaves only `alembic_version`.

## Audit

- A successful import writes `data.import` with the file name, row and column counts, the quality
  score and how many rows were stored.
- A refused file writes `data.import.rejected` with the reason code, so a rejected upload is still
  evidence.
- A caller without `data.import` writes `access.denied` through the shared permission check.

## Tests

- `backend/tests/test_profiling.py` - 15 tests: parsing, encodings, delimiters, duplicate headers,
  type detection, duplicates, missing values, size and format limits, and an XLSX containing a
  formula that must not be evaluated.
- `backend/tests/test_api_data.py` - 12 tests: CSV and XLSX upload, list, detail, dashboard totals and
  trend, isolation between two organisations, a role without the permission, missing token, empty
  file, unsupported format, oversized upload, audit write.

- Column operations, worksheet choice, history and coded issues add 20 more, so the module carries 47
  tests of its own.

Full suite at this commit: 197 tests, 0 failures.

## Localisation

The panels, labels, buttons and headings are translated and the layout mirrors properly in Arabic.
Issue sentences are now built in the page language from the issue's code and parameters, so an Arabic
page reads "الصف 4 مكرر نسخة طبق الأصل من صف سابق." instead of an English sentence. The English
sentence the server stores is only a fallback for a code the page does not know yet.

Column names and the dataset name stay exactly as they appear in the uploaded file, in the file's own
language, because renaming them would misrepresent the source data. A user who wants a different
label can rename the column, and that rename is recorded in the audit trail.

## Cleaning and column operations

`POST /api/v1/data/datasets/{id}/clean` applies `drop_duplicates` and/or `drop_incomplete`. Cleaning
only removes rows; it never invents a value. The dataset is re-profiled afterwards and a new import
run records rows before, rows after and what was removed.

`POST /api/v1/data/datasets/{id}/columns` takes one of three actions:

| Action | Effect |
| --- | --- |
| `rename` | Changes the column label. Values are untouched, and the audit records the old and new name |
| `drop` | Removes the column and its values from every stored row, renumbers the remaining columns, and refuses to remove the last column |
| `type` | Sets a type by hand. The column is marked `type_source: manual` so the report shows which types were detected and which were chosen |

## Filling missing values

`POST /api/v1/data/datasets/{id}/clean` also accepts a `fill` object:

```json
{"fill": {"column": "units", "strategy": "constant", "value": "0"}}
```

Three strategies: `constant` (the value you type), `mean` (the average of the column's own non-empty
numbers, refused on a text column) and `mode` (the most common non-empty value). The number of cells
filled is recorded in the cleaning run and in the audit payload. Nothing is guessed: a column with no
numbers cannot be filled with a mean, and the refusal says why.

## Column mapping

`POST /api/v1/data/datasets/{id}/mapping` stores which column plays which role for this dataset:
`date`, `revenue`, `units`, `stock`, `reorder`, `cost`, `sku`, `region`. An explicit mapping wins over
name detection, so a column called `gmv_egp` can be declared the revenue column and the KPI layer uses
it. Unknown roles and unknown columns are refused, and the mapping is audited as `data.mapping.set`.

## Importing every worksheet

The upload accepts `all_sheets=true` for an `.xlsx` file. Each worksheet becomes its own dataset with
its own profile, import run and quality report, named after the sheet. Nothing is merged silently.
The endpoint then returns a bundle with the count and the datasets instead of a single dataset.

## Worksheets and history

- `POST /api/v1/data/sheets` lists the worksheets of an XLSX file before importing anything.
- The upload accepts a `sheet` form field; an unknown worksheet name is refused with a message, and a
  CSV given a sheet name is refused because it has none.
- `GET /api/v1/data/datasets/{id}/runs` returns every import and cleaning run, newest first, with rows
  kept and total, rejected rows and the quality score. The app shows this as Import history under the
  quality report.

## Not built yet

- Scheduled or repeated imports, and imports from a database connection.
- Deleting a dataset from the interface (the API does not expose a delete yet, on purpose: an import
  is evidence and should not disappear without a decision).
