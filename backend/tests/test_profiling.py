"""Tests for reading and profiling uploaded CSV and XLSX files."""

from __future__ import annotations

import io

import pytest
from openpyxl import Workbook

from app.modules.data import profiling
from app.modules.data.profiling import (
    MAX_BYTES,
    ProfileError,
    detect_type,
    profile,
    profile_file,
    read_csv,
    read_table,
    read_xlsx,
)

SALES_CSV = (
    b"date,sku,units,revenue\n"
    b"2026-01-01,A-100,10,500.5\n"
    b"2026-01-02,A-100,12,610\n"
    b"2026-01-03,B-200,,300\n"
    b"2026-01-03,B-200,,300\n"
)


def test_csv_is_parsed_with_headers_and_rows() -> None:
    table = read_csv(SALES_CSV)
    assert table.headers == ["date", "sku", "units", "revenue"]
    assert len(table.rows) == 4
    assert table.rows[0] == ["2026-01-01", "A-100", "10", "500.5"]


def test_csv_with_utf8_bom_and_semicolon_delimiter() -> None:
    data = "\ufeffالمدينة;المبيعات\nالقاهرة;120\nالجيزة;80\n".encode("utf-8")
    table = read_csv(data)
    assert table.headers == ["المدينة", "المبيعات"]
    assert table.rows[1] == ["الجيزة", "80"]


def test_blank_rows_are_dropped() -> None:
    table = read_csv(b"a,b\n1,2\n,\n3,4\n")
    assert len(table.rows) == 2


def test_duplicate_headers_are_made_unique() -> None:
    table = read_csv(b"units,units,units\n1,2,3\n")
    assert table.headers == ["units", "units_2", "units_3"]


def test_profile_counts_types_missing_values_and_duplicates() -> None:
    table = read_csv(SALES_CSV)
    result = profile(table)
    types = {column.name: column.detected_type for column in result.columns}
    assert types == {"date": "date", "sku": "text", "units": "integer", "revenue": "number"}
    assert result.row_count == 4
    assert result.column_count == 4
    assert result.duplicate_rows == 1
    assert result.missing_cells == 2
    assert 0 < result.quality_score <= 100
    assert any(issue["issue_type"] == "duplicate_row" for issue in result.issues)


def test_clean_file_scores_high() -> None:
    data = b"sku,units\nA-1,10\nA-2,12\nA-3,9\n"
    result = profile(read_csv(data))
    assert result.duplicate_rows == 0
    assert result.missing_cells == 0
    assert result.quality_score >= 90


def test_header_only_file_scores_zero_and_says_why() -> None:
    result = profile(read_csv(b"sku,units\n"))
    assert result.row_count == 0
    assert result.quality_score == 0.0
    assert any("no data rows" in issue["message"] for issue in result.issues)


def test_detect_type_rules() -> None:
    assert detect_type(["1", "2", "3"]) == "integer"
    assert detect_type(["1", "2.5", "3"]) == "number"
    assert detect_type(["2026-01-01", "2026-02-01"]) == "date"
    assert detect_type(["yes", "no"]) == "boolean"
    assert detect_type(["1", "text"]) == "mixed"
    assert detect_type([]) == "empty"
    assert detect_type(["", "  "]) == "empty"


def test_empty_and_oversized_files_are_refused() -> None:
    with pytest.raises(ProfileError) as empty:
        read_csv(b"")
    assert empty.value.code == "empty_file"

    with pytest.raises(ProfileError) as big:
        read_csv(b"a\n" + b"0" * (MAX_BYTES + 1))
    assert big.value.code == "file_too_large"


def test_unsupported_formats_are_refused() -> None:
    with pytest.raises(ProfileError) as legacy:
        read_table("book.xls", b"whatever")
    assert legacy.value.code == "unsupported_format"
    with pytest.raises(ProfileError) as other:
        read_table("notes.pdf", b"%PDF")
    assert other.value.code == "unsupported_format"


def _workbook_bytes(formula: bool = False) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Sales"
    sheet.append(["date", "sku", "units", "revenue"])
    sheet.append(["2026-01-01", "A-100", 10, 500.5])
    sheet.append(["2026-01-02", "A-100", 12, 610])
    if formula:
        sheet["E1"] = "computed"
        sheet["E2"] = "=1+1"
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_xlsx_is_read_as_values_not_formulas() -> None:
    table = read_xlsx(_workbook_bytes(formula=True))
    assert table.sheet_name == "Sales"
    assert table.headers[:4] == ["date", "sku", "units", "revenue"]
    assert len(table.rows) == 2
    # The formula cell is returned as Excel's cached value (None here, because
    # this workbook was written without a calculation pass) and never evaluated.
    assert table.rows[0][4] == ""


def test_xlsx_profile_end_to_end() -> None:
    table, result = profile_file("sales.xlsx", _workbook_bytes())
    assert result.row_count == 2
    assert {c.name for c in result.columns} == {"date", "sku", "units", "revenue"}
    assert result.quality_score > 80


def test_reader_rejects_a_corrupt_workbook() -> None:
    with pytest.raises(ProfileError) as broken:
        read_xlsx(b"not a workbook at all")
    assert broken.value.code == "unreadable"


def test_profile_file_dispatches_on_extension() -> None:
    table, result = profile_file("sales.csv", SALES_CSV)
    assert result.row_count == 4
    assert table.headers[1] == "sku"


def test_limits_are_exposed_as_constants() -> None:
    assert profiling.MAX_ROWS >= 1000
    assert profiling.MAX_COLUMNS >= 50
    assert profiling.MAX_BYTES >= 1024 * 1024
