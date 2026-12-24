# Module 02 - Data management

Status: **in development, first vertical slice complete.** Upload, profiling, quality report and a
dashboard computed from the imported rows all work end to end against the local app. Cleaning
actions, column mapping and multi-sheet selection are not built yet and are listed at the end.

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
| GET | `/api/v1/data/datasets/{id}/dashboard` | KPIs and series computed from the stored rows |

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

Full suite at this commit: 145 tests, 0 failures.

## Known limitation in the Arabic interface

The panels, labels, buttons and headings are translated and the layout mirrors properly in Arabic.
Two things stay in English by design or by omission:

- column names and the dataset name are shown exactly as they appear in the uploaded file, because
  renaming them would misrepresent the source data;
- issue messages produced by the server (for example "This row repeats an earlier row exactly") are
  written in English. Translating them needs the issue to carry a code and parameters rather than a
  finished sentence, which is the next change to this module's issue model.

## Not built yet

- Cleaning actions (drop duplicate rows, fill or drop missing values, rename or drop columns) and a
  second pass that re-profiles after cleaning.
- Column mapping and a manual override of a detected type.
- Choosing a worksheet other than the first, and importing several sheets in one file.
- Import history per dataset (the table exists and records runs; the interface shows the latest one).
- Scheduled or repeated imports, and imports from a database connection.
