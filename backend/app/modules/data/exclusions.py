"""The rows a file carries that are not data.

Two kinds of row are common in a real spreadsheet and neither is a sale:

* the file's own **totals row** at the bottom ("الإجمالي", "Total", "Sum", or a
  last row with no label whose numbers equal the column sums);
* a row that repeats an earlier row **exactly**, which is usually a copy-paste.

Counting either one doubles a revenue figure, which is what happened on the
live site on 27 December 2026: a 676.50 file reported 1,513. Every reader of a
dataset goes through this module, so the dashboard, the analytics page, the
report and the export all leave out the same rows and can agree.
"""

from __future__ import annotations

import re
from typing import Any, Sequence

TOTALS_LABELS = {
    "الاجمالي",
    "الإجمالي",
    "اجمالي",
    "إجمالي",
    "الاجمالى",
    "الإجمالى",
    "المجموع",
    "مجموع",
    "الحسبة",
    "total",
    "totals",
    "grand total",
    "grandtotal",
    "sum",
    "subtotal",
    "sub total",
}

# How close a cell has to be to a column sum before the row is read as a totals
# row. Spreadsheets carry rounded money, so an exact match is too strict.
TOLERANCE = 0.01


def label_key(value: Any) -> str:
    """The word in a cell, lower-cased and with the decoration stripped."""

    text = str(value if value is not None else "").strip().lower()
    text = text.replace("ـ", "")
    text = re.sub(r"[\s\-_*:]+", " ", text)
    return text.strip(" .:")


def _number(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).replace(",", "").replace("٬", "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _numeric_positions(columns: Sequence[Any]) -> list[int]:
    return [
        column.position
        for column in columns
        if getattr(column, "detected_type", "") in {"integer", "number"}
    ]


def _looks_like_totals_label(row: Sequence[Any]) -> bool:
    for cell in row:
        if label_key(cell) in TOTALS_LABELS:
            return True
    return False


def exclusion_map(values: Sequence[Sequence[Any]], columns: Sequence[Any]) -> dict[int, str]:
    """Which rows must not be counted, by index, with the reason.

    ``totals`` for the file's own summary row, ``duplicate`` for an exact
    repeat of an earlier row.
    """

    reasons: dict[int, str] = {}
    seen: set[tuple[str, ...]] = set()
    positions = _numeric_positions(columns)

    for index, row in enumerate(values):
        key = tuple(str(cell).strip() for cell in row)
        if _looks_like_totals_label(row):
            reasons[index] = "totals"
            continue
        if key in seen:
            reasons[index] = "duplicate"
            continue
        seen.add(key)

    # A last row with no label at all whose numbers are the column sums: that is
    # a totals row whose label the person deleted.
    if values and positions and (len(values) - 1) not in reasons:
        last = values[-1]
        labels = [label_key(cell) for cell in last]
        if not any(labels):
            matches = 0
            for position in positions:
                total = 0.0
                counted = 0
                for index, row in enumerate(values[:-1]):
                    if index in reasons:
                        continue
                    number = _number(row[position] if position < len(row) else None)
                    if number is not None:
                        total += number
                        counted += 1
                cell = _number(last[position] if position < len(last) else None)
                if counted and cell is not None and abs(cell - total) <= TOLERANCE:
                    matches += 1
            if matches:
                reasons[len(values) - 1] = "totals"

    return reasons


def counted_rows(values: Sequence[Sequence[Any]], columns: Sequence[Any]) -> tuple[list[list[Any]], dict[int, str]]:
    """The rows that may be counted, and the ones left out."""

    reasons = exclusion_map(values, columns)
    kept = [list(row) for index, row in enumerate(values) if index not in reasons]
    return kept, reasons


def exclusion_summary(values: Sequence[Sequence[Any]], reasons: dict[int, str]) -> dict[str, Any]:
    """What a reader is owed about the rows that were left out."""

    totals = [index for index, reason in reasons.items() if reason == "totals"]
    duplicates = [index for index, reason in reasons.items() if reason == "duplicate"]
    return {
        "rows_in_file": len(values),
        "rows_counted": len(values) - len(reasons),
        "totals_rows": len(totals),
        "duplicate_rows": len(duplicates),
        "details": [
            {"row": index + 2, "reason": reason}
            for index, reason in sorted(reasons.items())
        ],
    }
