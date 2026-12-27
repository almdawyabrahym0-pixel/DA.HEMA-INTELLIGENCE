"""Reading and profiling uploaded CSV and Excel files.

Rules that this module never breaks:

* An uploaded file is treated as data only. A CSV is parsed with the standard
  library; a JSON file is read with the standard library's ``json`` module; an
  XLSX is read with ``openpyxl`` in ``data_only=True`` mode, which
  returns the value Excel cached for a cell and never evaluates a formula.
  Nothing in an uploaded file is executed, imported or trusted for its paths.
* Everything is bounded: file size, row count and column count are checked
  before any work happens, so a hostile file cannot exhaust memory.
* The profile is computed from the data and reported with its own counts. No
  number is invented; where a value is unknown it is left out or counted as
  missing.
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Iterable, Sequence

MAX_BYTES = 25 * 1024 * 1024
MAX_ROWS = 200_000
MAX_COLUMNS = 200
SAMPLE_SIZE = 5
CSV_ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")

_INT = re.compile(r"^-?\d{1,15}$")
_NUMBER = re.compile(r"^-?\d{1,15}(\.\d{1,10})?$")
_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%d-%m-%Y")
_BOOLS = {"true", "false", "yes", "no", "نعم", "لا"}


class ProfileError(ValueError):
    """The file cannot be read as tabular data."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Table:
    """A parsed table: header names and rows of raw string values."""

    headers: list[str]
    rows: list[list[str]] = field(default_factory=list)
    sheet_name: str | None = None


@dataclass
class ColumnProfile:
    position: int
    name: str
    detected_type: str
    null_count: int
    distinct_count: int
    sample_values: list[str]


@dataclass
class Profile:
    row_count: int
    column_count: int
    columns: list[ColumnProfile]
    duplicate_rows: int
    missing_cells: int
    quality_score: float
    issues: list[dict[str, Any]]

    def as_dict(self) -> dict[str, Any]:
        return {
            "row_count": self.row_count,
            "column_count": self.column_count,
            "duplicate_rows": self.duplicate_rows,
            "missing_cells": self.missing_cells,
            "quality_score": self.quality_score,
            "columns": [
                {
                    "position": c.position,
                    "name": c.name,
                    "detected_type": c.detected_type,
                    "null_count": c.null_count,
                    "distinct_count": c.distinct_count,
                    "sample_values": c.sample_values,
                }
                for c in self.columns
            ],
            "issues": self.issues,
        }


def _check_size(size: int) -> None:
    if size == 0:
        raise ProfileError("empty_file", "The file is empty.")
    if size > MAX_BYTES:
        raise ProfileError(
            "file_too_large",
            f"The file is larger than the {MAX_BYTES // (1024 * 1024)} MB limit.",
        )


def _normalise_headers(raw: Sequence[Any]) -> list[str]:
    headers: list[str] = []
    seen: dict[str, int] = {}
    for index, value in enumerate(raw):
        name = str(value).strip() if value is not None else ""
        if not name:
            name = f"column_{index + 1}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1
        headers.append(name)
    return headers


def read_csv(data: bytes) -> Table:
    """Parse CSV bytes with the standard library, trying common encodings."""

    _check_size(len(data))
    text: str | None = None
    for encoding in CSV_ENCODINGS:
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ProfileError("unreadable", "The file is not text in a supported encoding.")
    if not text.strip():
        raise ProfileError("empty_file", "The file contains no rows.")

    sample = text[:8192]
    try:
        dialect: Any = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel

    reader = csv.reader(io.StringIO(text), dialect)
    try:
        header_row = next(reader)
    except StopIteration:
        raise ProfileError("empty_file", "The file contains no header row.") from None
    headers = _normalise_headers(header_row)
    if len(headers) > MAX_COLUMNS:
        raise ProfileError(
            "too_many_columns", f"The file has more than {MAX_COLUMNS} columns."
        )

    rows: list[list[str]] = []
    for raw in reader:
        if not any(str(cell).strip() for cell in raw):
            continue
        row = [str(cell).strip() for cell in raw[: len(headers)]]
        if len(row) < len(headers):
            row.extend([""] * (len(headers) - len(row)))
        rows.append(row)
        if len(rows) > MAX_ROWS:
            raise ProfileError(
                "too_many_rows", f"The file has more than {MAX_ROWS:,} rows."
            )
    return Table(headers=headers, rows=rows)


def list_sheets(data: bytes) -> list[str]:
    """Names of the worksheets in a workbook, in workbook order."""

    _check_size(len(data))
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise ProfileError("unreadable", f"The workbook could not be read: {exc}") from exc
    try:
        return list(workbook.sheetnames)
    finally:
        workbook.close()


def read_xlsx(data: bytes, sheet_name: str | None = None) -> Table:
    """Parse the first worksheet of an XLSX file as values only.

    ``data_only=True`` returns the cached result of a formula, never the
    formula itself, and openpyxl never evaluates anything. A workbook whose
    formulas were never calculated by Excel yields ``None`` for those cells,
    which is reported as a missing value rather than guessed.
    """

    _check_size(len(data))
    from openpyxl import load_workbook  # imported lazily so CSV uploads need nothing extra

    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - any parse failure is the same to the caller
        raise ProfileError("unreadable", f"The workbook could not be read: {exc}") from exc

    try:
        if sheet_name is None:
            sheet = workbook.worksheets[0]
        else:
            if sheet_name not in workbook.sheetnames:
                raise ProfileError(
                    "sheet_not_found",
                    "This workbook has no worksheet called '" + sheet_name + "'.",
                )
            sheet = workbook[sheet_name]
        iterator = sheet.iter_rows(values_only=True)
        header_row = next(iterator, None)
        if header_row is None:
            raise ProfileError("empty_file", "The first worksheet is empty.")
        headers = _normalise_headers(list(header_row))
        if len(headers) > MAX_COLUMNS:
            raise ProfileError(
                "too_many_columns", f"The file has more than {MAX_COLUMNS} columns."
            )
        rows: list[list[str]] = []
        for raw in iterator:
            values = list(raw[: len(headers)])
            if not any(v is not None and str(v).strip() for v in values):
                continue
            row = ["" if v is None else str(v).strip() for v in values]
            if len(row) < len(headers):
                row.extend([""] * (len(headers) - len(row)))
            rows.append(row)
            if len(rows) > MAX_ROWS:
                raise ProfileError(
                    "too_many_rows", f"The file has more than {MAX_ROWS:,} rows."
                )
        return Table(headers=headers, rows=rows, sheet_name=sheet.title)
    finally:
        workbook.close()


JSON_RECORD_KEYS = ("rows", "data", "records", "items", "results")


def _json_text(data: bytes) -> str:
    for encoding in CSV_ENCODINGS:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ProfileError("unreadable_text", "The file is not text in a recognised encoding.")


def _json_cell(value: Any) -> str:
    """One JSON value as the text the rest of the pipeline works in.

    A nested object or list is kept as compact JSON rather than flattened or
    dropped, so nothing in the file disappears without the reader knowing.
    """

    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return value.strip()
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _json_records(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        records = payload
    elif isinstance(payload, dict):
        records = None
        for key in JSON_RECORD_KEYS:
            candidate = payload.get(key)
            if isinstance(candidate, list):
                records = candidate
                break
        if records is None:
            # one object is one row, which is what a single-record export is
            records = [payload]
    else:
        raise ProfileError(
            "json_not_records",
            "A JSON import must be a list of records, or an object holding one under "
            + ", ".join(JSON_RECORD_KEYS)
            + ".",
        )

    if not records:
        raise ProfileError("empty_file", "The file holds no records.")
    for position, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            raise ProfileError(
                "json_not_records",
                f"Record {position} is not an object with named fields.",
            )
    return records


def read_json(data: bytes) -> Table:
    """Parse a JSON file as a table: one row per record, one column per field.

    The header is the union of the field names in the order they first appear,
    so a record that leaves a field out is counted as missing rather than
    shifting the row. Nothing is evaluated: the file is read as data only.
    """

    _check_size(len(data))
    text = _json_text(data)
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as error:
        raise ProfileError(
            "invalid_json",
            f"This is not valid JSON: {error.msg} at line {error.lineno}, column {error.colno}.",
        ) from error

    records = _json_records(payload)
    if len(records) > MAX_ROWS:
        raise ProfileError("too_many_rows", f"The file has more than {MAX_ROWS:,} rows.")

    headers: list[str] = []
    for record in records:
        for key in record:
            name = str(key)
            if name not in headers:
                headers.append(name)
                if len(headers) > MAX_COLUMNS:
                    raise ProfileError(
                        "too_many_columns",
                        f"The file has more than {MAX_COLUMNS} columns.",
                    )
    if not headers:
        raise ProfileError("empty_file", "The records have no named fields.")

    rows = [[_json_cell(record.get(name)) for name in headers] for record in records]
    return Table(headers=headers, rows=rows)


def read_table(filename: str, data: bytes, sheet_name: str | None = None) -> Table:
    """Pick the parser from the file name, and refuse anything else."""

    lowered = filename.lower()
    if lowered.endswith(".csv") or lowered.endswith(".txt"):
        if sheet_name:
            raise ProfileError(
                "sheet_not_supported", "A CSV file has no worksheets to choose from."
            )
        return read_csv(data)
    if lowered.endswith(".xlsx"):
        return read_xlsx(data, sheet_name=sheet_name)
    if lowered.endswith(".json"):
        if sheet_name:
            raise ProfileError(
                "sheet_not_supported", "A JSON file has no worksheets to choose from."
            )
        return read_json(data)
    if lowered.endswith(".xls"):
        raise ProfileError(
            "unsupported_format",
            "The old .xls format is not supported. Save the file as .xlsx or .csv.",
        )
    raise ProfileError(
        "unsupported_format", "Only .csv, .xlsx and .json files can be imported."
    )


def detect_type(values: Iterable[str]) -> str:
    """Classify a column from its non-empty values.

    The rule is deliberately conservative: a column is numeric only if every
    non-empty value parses as a number, and mixed otherwise. Guessing a type
    from a majority would silently corrupt a column with one bad cell.
    """

    seen = 0
    kinds: set[str] = set()
    for value in values:
        text = value.strip()
        if not text:
            continue
        seen += 1
        if _INT.match(text):
            kinds.add("integer")
        elif _NUMBER.match(text):
            # A whole number written as 7.0 is still the same column type as 7,
            # so integers and decimals never make a column "mixed".
            kinds.add("integer" if float(text).is_integer() else "number")
        elif text.lower() in _BOOLS:
            kinds.add("boolean")
        elif _looks_like_date(text):
            kinds.add("date")
        else:
            kinds.add("text")
    if seen == 0:
        return "empty"
    if kinds == {"integer", "number"}:
        return "number"
    if len(kinds) > 1:
        return "mixed"
    return next(iter(kinds))


def _looks_like_date(text: str) -> bool:
    for fmt in _DATE_FORMATS:
        try:
            datetime.strptime(text, fmt)
            return True
        except ValueError:
            continue
    return False


def _as_number(text: str) -> float | None:
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def profile(table: Table) -> Profile:
    """Profile a parsed table: types, missing values, duplicates, quality score."""

    if not table.headers:
        raise ProfileError("empty_file", "The file has no columns.")
    row_count = len(table.rows)
    column_count = len(table.headers)
    issues: list[dict[str, Any]] = []
    columns: list[ColumnProfile] = []
    missing_cells = 0

    for position, name in enumerate(table.headers):
        values = [row[position] if position < len(row) else "" for row in table.rows]
        non_empty = [v for v in values if v.strip()]
        null_count = len(values) - len(non_empty)
        missing_cells += null_count
        detected = detect_type(non_empty)
        distinct = len({v for v in non_empty})
        sample = non_empty[:SAMPLE_SIZE]
        columns.append(
            ColumnProfile(
                position=position,
                name=name,
                detected_type=detected,
                null_count=null_count,
                distinct_count=distinct,
                sample_values=sample,
            )
        )
        if detected == "empty" and row_count > 0:
            issues.append(
                {
                    "issue_type": "missing_value",
                    "code": "column_empty",
                    "params": {"column": name},
                    "column_name": name,
                    "row_number": None,
                    "message": f"The column '{name}' is empty in every row.",
                }
            )
        elif null_count and row_count:
            share = null_count / row_count
            if share >= 0.2:
                issues.append(
                    {
                        "issue_type": "missing_value",
                        "code": "missing_share",
                        "params": {
                            "column": name,
                            "missing": null_count,
                            "total": row_count,
                            "percent": round(share * 100),
                        },
                        "column_name": name,
                        "row_number": None,
                        "message": (
                            f"{null_count} of {row_count} rows have no value in "
                            f"'{name}' ({share:.0%})."
                        ),
                    }
                )
        if detected == "mixed":
            issues.append(
                {
                    "issue_type": "type_mismatch",
                    "code": "mixed_type",
                    "params": {"column": name},
                    "column_name": name,
                    "row_number": None,
                    "message": (
                        f"The column '{name}' mixes numbers, dates or text, so it cannot be "
                        "treated as one type."
                    ),
                }
            )
        if detected in {"integer", "number"}:
            negatives = [v for v in non_empty if (_as_number(v) or 0) < 0]
            if negatives:
                issues.append(
                    {
                        "issue_type": "negative_value",
                        "code": "negative_values",
                        "params": {"column": name, "count": len(negatives)},
                        "column_name": name,
                        "row_number": None,
                        "message": f"{len(negatives)} rows in '{name}' are negative.",
                    }
                )

    seen_rows: set[tuple[str, ...]] = set()
    duplicate_rows = 0
    for position, row in enumerate(table.rows):
        # The row number is the position in the file (header is row 1), so the
        # report points at the duplicate itself, not at the row it repeats.
        row_number = position + 2
        key = tuple(row)
        if key in seen_rows:
            duplicate_rows += 1
            if duplicate_rows <= 10:
                issues.append(
                    {
                        "issue_type": "duplicate_row",
                        "code": "duplicate_row",
                        "params": {"row": row_number},
                        "column_name": None,
                        "row_number": row_number,
                        "message": "This row repeats an earlier row exactly.",
                    }
                )
        else:
            seen_rows.add(key)

    # The file's own totals row is not a sale. It is named in the report and
    # left out of every figure (27 Dec 2026: it doubled a revenue total).
    from app.modules.data.exclusions import label_key, TOTALS_LABELS

    totals_rows = 0
    for position, row in enumerate(table.rows):
        if any(label_key(cell) in TOTALS_LABELS for cell in row):
            totals_rows += 1
            issues.append(
                {
                    "issue_type": "totals_row",
                    "code": "totals_row",
                    "params": {"row": position + 2},
                    "column_name": None,
                    "row_number": position + 2,
                    "message": "This row is the file's own total, so it is left out of every figure.",
                }
            )

    # A file with no number, no date and no value that repeats is not a
    # business table. "hello,world" was imported with a quality score of 85,
    # which reads as "mostly fine" when it means "this is not data" (sweep
    # item 14).
    has_measure = any(
        column.detected_type in {"integer", "number", "date", "boolean"} for column in columns
    )
    has_repeat = any(
        column.distinct_count and row_count and column.distinct_count < row_count
        for column in columns
    )
    not_business_data = bool(row_count) and not has_measure and not has_repeat
    if not_business_data:
        issues.append(
            {
                "issue_type": "not_business_data",
                "code": "not_business_data",
                "params": {},
                "column_name": None,
                "row_number": None,
                "message": (
                    "This file does not look like business data: no column holds a number or a "
                    "date, and no column repeats a value. Check that it is the file you meant to "
                    "import."
                ),
            }
        )

    total_cells = row_count * column_count
    missing_share = (missing_cells / total_cells) if total_cells else 0.0
    duplicate_share = (duplicate_rows / row_count) if row_count else 0.0
    mismatch_columns = sum(1 for c in columns if c.detected_type == "mixed")
    mismatch_share = (mismatch_columns / column_count) if column_count else 0.0

    score = 100.0
    score -= min(60.0, missing_share * 100.0)
    score -= min(25.0, duplicate_share * 100.0)
    score -= min(15.0, mismatch_share * 100.0)
    if row_count == 0:
        score = 0.0
        issues.append(
            {
                "issue_type": "missing_value",
                "code": "no_rows",
                "params": {},
                "column_name": None,
                "row_number": None,
                "message": "The file has a header but no data rows.",
            }
        )
    if not_business_data:
        # The score is a judgement about the rows, and these rows are not a
        # business table: it must not read as a healthy import.
        score = min(score, 40.0)
    quality_score = round(max(0.0, min(100.0, score)), 1)

    return Profile(
        row_count=row_count,
        column_count=column_count,
        columns=columns,
        duplicate_rows=duplicate_rows,
        missing_cells=missing_cells,
        quality_score=quality_score,
        issues=issues,
    )


def profile_file(
    filename: str, data: bytes, sheet_name: str | None = None
) -> tuple[Table, Profile]:
    """Read and profile one uploaded file in a single call."""

    table = read_table(filename, data, sheet_name=sheet_name)
    return table, profile(table)


def summarise_dates(values: Iterable[str]) -> list[date]:
    """Best-effort date parsing used by the dashboard later; never raises."""

    found: list[date] = []
    for value in values:
        for fmt in _DATE_FORMATS:
            try:
                found.append(datetime.strptime(value.strip(), fmt).date())
                break
            except ValueError:
                continue
    return found
