"""Reading and profiling uploaded CSV and Excel files.

Rules that this module never breaks:

* An uploaded file is treated as data only. A CSV is parsed with the standard
  library; an XLSX is read with ``openpyxl`` in ``data_only=True`` mode, which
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
    if lowered.endswith(".xls"):
        raise ProfileError(
            "unsupported_format",
            "The old .xls format is not supported. Save the file as .xlsx or .csv.",
        )
    raise ProfileError(
        "unsupported_format", "Only .csv and .xlsx files can be imported."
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
