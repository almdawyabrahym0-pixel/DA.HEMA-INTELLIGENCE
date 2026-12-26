"""The PDF writer: a real file, with the structure a reader expects."""

from __future__ import annotations

import re

from app.modules.reports.pdf import PdfDocument, render_report, wrap


def _xref_offsets(data: bytes) -> list[int]:
    start = int(re.search(rb"startxref\s+(\d+)", data).group(1))
    assert data[start : start + 4] == b"xref"
    table = data[start:].split(b"trailer")[0]
    lines = table.splitlines()[2:]
    offsets = []
    for line in lines:
        if line.strip().endswith(b"n"):
            offsets.append(int(line.split()[0]))
    return offsets


def test_the_file_has_the_structure_a_pdf_reader_expects():
    document = PdfDocument()
    document.text("Hello")
    data = document.to_bytes(title="Test")
    assert data.startswith(b"%PDF-1.4")
    assert data.rstrip().endswith(b"%%EOF")
    assert b"/Type /Catalog" in data
    assert b"/Type /Pages" in data
    assert b"/Type /Page " in data
    # every xref offset really points at "<n> 0 obj"
    for number, offset in enumerate(_xref_offsets(data), start=1):
        assert data[offset:].startswith(("%d 0 obj" % number).encode())


def test_text_is_drawn_and_special_characters_are_escaped():
    document = PdfDocument()
    document.text("Margin (gross) \\ net")
    data = document.to_bytes(title="Escape")
    assert b"Margin \\(gross\\) \\\\ net" in data


def test_a_long_document_gets_more_pages_and_a_page_count():
    document = PdfDocument()
    for index in range(200):
        document.text("Line %d with enough words to take real space on the page." % index)
    data = document.to_bytes(title="Long")
    pages = data.count(b"/Type /Page ") + data.count(b"/Type /Page/")
    assert pages >= 2
    assert b"/Count %d" % pages in data


def test_wrapping_never_drops_words():
    text = "one two three four five six seven eight nine ten"
    lines = wrap(text, size=10, width=80)
    assert " ".join(lines).split() == text.split()
    assert all(len(line) <= 20 for line in lines)


def test_a_report_renders_with_its_figures_and_the_forecast_note():
    payload = {
        "dataset_name": "Sales 2026",
        "source_file": "sales.csv",
        "quality": {"score": 97.5, "rows": 120, "missing_cells": 3, "duplicate_rows": 0},
        "kpis": [
            {
                "code": "revenue",
                "label": "Revenue",
                "value": 12600,
                "unit": "EGP",
                "definition": "Total revenue in the period.",
                "formula": "Sum of revenue over the period.",
                "columns": ["revenue"],
            }
        ],
        "forecast": {
            "chosen": "trend",
            "forecast": [{"period": "2026-10", "value": 1900, "low": 1700, "high": 2100}],
            "models": [{"name": "trend", "mae": 0, "mape": 0}],
            "note": "A forecast is a projection with a measured error, not a fact.",
        },
    }
    data = render_report(payload, report_name="Board pack", generated_at="2026-12-24 22:00", period="all data")
    assert data.startswith(b"%PDF-1.4")
    assert b"Board pack" in data
    # A money figure is written the way the page writes it (final review, item 10).
    assert b"Revenue: 12,600 EGP" in data
    assert b"Sum of revenue over the period." in data
    assert b"projection with a measured error" in data
    assert b"Page 1 of 1" in data


def test_a_straight_line_forecast_says_there_is_no_spread_instead_of_a_fake_range():
    payload = {
        "dataset_name": "Trend",
        "source_file": "trend.csv",
        "quality": {},
        "kpis": [{"code": "items", "label": "items", "value": 1, "unit": "items", "definition": "d", "formula": "f", "columns": ["sku"]}],
        "forecast": {
            "chosen": "linear_trend",
            "forecast": [{"period": "2026-10", "value": 1900, "low": 1900, "high": 1900}],
            "models": [],
            "note": "A forecast is a projection with a measured error, not a fact.",
        },
    }
    data = render_report(payload, report_name="Straight", generated_at="2026-12-24 22:00", period="all data")
    assert b"no spread to quote" in data
    assert b"range 1900 to 1900" not in data
    assert b"1 item" in data
    assert b"1 items" not in data
