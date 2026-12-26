"""Arabic in a PDF: shaped, right to left, and readable.

The report name used to print as "????? QA - ?????? 2026", because the writer
draws with Helvetica and no base-14 font has an Arabic glyph. The bundled Noto
Sans Arabic is now embedded when a line needs it, so these tests hold the three
things that make the page readable: the letters are shaped into their
contextual forms, the line is laid out right to left, and the glyphs are mapped
back to the letters so the text can be copied.
"""

from __future__ import annotations

import re
import uuid

import pytest

from app.modules.reports import arabic
from app.modules.reports.pdf import HELVETICA_WIDTHS, PdfDocument, render_report

ARABIC_NAME = "تقرير QA - ديسمبر 2026"

PAYLOAD = {
    "dataset_name": "مبيعات 2026",
    "source_file": "sales_2026.csv",
    "quality": {"score": 100, "rows": 180, "missing_cells": 0, "duplicate_rows": 0},
    "kpis": [
        {
            "code": "revenue",
            "label": "الإيرادات",
            "value": 2047724.64,
            "unit": "money",
            "definition": "إجمالي الإيرادات المسجلة في الفترة.",
            "formula": "مجموع 'الإيرادات' على صفوف الفترة.",
            "columns": ["revenue"],
        },
        {
            "code": "gross_margin",
            "label": "هامش الربح الإجمالي",
            "value": 52.58,
            "unit": "percent",
            "definition": "الربح الإجمالي كنسبة من الإيرادات في الفترة.",
            "formula": "الربح الإجمالي مقسوم على الإيرادات، مضروب في ١٠٠.",
            "columns": ["revenue", "unit_cost"],
        },
    ],
    "forecast": {"chosen": "linear_trend", "forecast": [], "note": "التوقع تقدير بخطأ مقاس."},
}


def _mapped_letters(data: bytes) -> set[str]:
    """Every character the PDF's ToUnicode table can produce."""

    found: set[str] = set()
    for block in re.findall(rb"beginbfchar(.*?)endbfchar", data, re.S):
        for _gid, code in re.findall(rb"<([0-9A-Fa-f]{4})> <([0-9A-Fa-f]+)>", block):
            found.add(bytes.fromhex(code.decode()).decode("utf-16-be"))
    return found


def _letters(run) -> str:
    return "".join(base for _glyph, base in run[1])


def test_a_letter_takes_the_form_its_neighbours_ask_for():
    # Seen joins both ways in the middle of a word: initial form first.
    shaped = arabic.shape("سلام")
    # Seen takes its initial form, the lam-alef ligature takes its final form
    # because the seen joins it, and the meem closes the word.
    assert [glyph for glyph, _base in shaped] == ["\ufeb3", "\ufefc", "\ufee2"]
    # Lam + alef is one glyph, not two letters.
    assert len(arabic.shape("لا")) == 1
    assert arabic.shape("لا")[0][0] == "\ufefb"


def test_a_line_of_arabic_is_laid_out_right_to_left():
    runs = arabic.visual("تقرير QA - ديسمبر 2026")
    # Drawn left to right on the page, so the year comes first and the first
    # word of the sentence comes last.
    assert _letters(runs[0]) == "2026"
    # The last run is the first word of the sentence, drawn reversed.
    assert _letters(runs[-1]) == "تقرير"[::-1]
    # The digits keep their own order: 2026, never 6202.
    assert _letters(runs[0]) == "2026"
    assert all(run[0] is False for run in runs if _letters(run) == "2026")


def test_words_keep_their_spaces_inside_an_arabic_sentence():
    runs = arabic.visual("مجموع الإيرادات على صفوف الفترة.")
    assert len(runs) == 1
    text = _letters(runs[0])
    # Reversed for drawing, so the full stop comes first and the words are
    # separated, not run together.
    assert text.startswith(".")
    assert " " in text
    assert "مجموعالإيرادات" not in text


def test_a_report_named_in_arabic_embeds_a_font_and_keeps_the_letters():
    data = render_report(PAYLOAD, report_name=ARABIC_NAME, generated_at="2026-12-26 17:00", period="2026")
    assert data.startswith(b"%PDF-1.4")
    assert b"/FontFile2" in data, "the Arabic font has to travel inside the file"
    assert b"/Subtype /Type0" in data
    assert b"/Identity-H" in data
    # The name is in the document's own title, in UTF-16, not as question marks.
    assert b"<FEFF" in data
    assert b"?" not in data.split(b"/Title", 1)[1].split(b"/Producer", 1)[0]


def test_the_glyphs_map_back_to_the_letters_that_were_written():
    data = render_report(PAYLOAD, report_name=ARABIC_NAME, generated_at="2026-12-26 17:00", period="2026")
    # A ToUnicode table, so selecting or copying the Arabic gives the Arabic.
    assert b"beginbfchar" in data
    assert b"<062A>" in data  # ت, the first letter of "تقرير"
    assert b"<062F>" in data  # د


def test_a_report_in_english_carries_no_embedded_font():
    """The embedded font is 244 KB, so a report that needs none does not ship it."""

    document = PdfDocument()
    document.text("Revenue report", size=12)
    data = document.to_bytes(title="Revenue report")
    assert b"/FontFile2" not in data
    assert len(data) < 20000


def test_a_percentage_prints_as_a_sign_not_a_word():
    data = render_report(
        {"kpis": [{"code": "m", "label": "Margin", "value": 52.58, "unit": "percent"}]},
        report_name="Margin",
        generated_at="now",
        period="2026",
    )
    assert b"52.58%" in data


def test_helvetica_widths_are_the_real_ones():
    """A shifted table misplaced every number on a mixed line."""

    assert HELVETICA_WIDTHS["0"] == 556
    assert HELVETICA_WIDTHS["A"] == 667
    assert HELVETICA_WIDTHS[" "] == 278
    assert len(HELVETICA_WIDTHS) == 95


@pytest.mark.parametrize("name", ["تقرير كامل بالعربي", "تقرير QA - ديسمبر 2026"])
def test_a_report_downloads_with_a_fully_arabic_name(api_client, session, seeded, name):
    from app.modules.identity.auth import create_organization, create_user

    user = create_user(session, email="pdf@data.test", full_name="PDF", password="correct horse battery")
    create_organization(session, name="PDF Co", slug="pdf-co", owner=user)
    session.commit()
    login = api_client.post(
        "/api/v1/auth/login", json={"email": "pdf@data.test", "password": "correct horse battery"}
    )
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    uploaded = api_client.post(
        "/api/v1/data/datasets",
        headers=headers,
        files={"file": ("s.csv", b"date,item,units,revenue,cost\n2026-01-01,A,2,100,40\n", "text/csv")},
        data={"name": "S"},
    )
    assert uploaded.status_code == 201, uploaded.text
    created = api_client.post(
        "/api/v1/reports",
        headers=headers,
        json={"dataset_id": uploaded.json()["id"], "name": name},
    )
    assert created.status_code == 201, created.text
    response = api_client.get(
        f"/api/v1/reports/{created.json()['id']}/download.pdf", headers=headers
    )
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")
    assert b"/FontFile2" in response.content


def test_an_arabic_report_carries_arabic_headings():
    """A report made from an Arabic page reads in Arabic, headings included."""

    payload = dict(PAYLOAD)
    payload["language"] = "ar"
    data = render_report(payload, report_name=ARABIC_NAME, generated_at="2026-12-26 17:00", period="all data")
    letters = _mapped_letters(data)
    for heading in ("جودة البيانات", "الأرقام الأساسية", "التوقعات", "المعادلة", "الأعمدة", "الملف"):
        missing = set(heading.replace(" ", "")) - letters
        assert not missing, (heading, missing)


def test_an_english_report_stays_english():
    payload = {
        "language": "en",
        "dataset_name": "Sales",
        "source_file": "sales.csv",
        "quality": {"score": 100, "rows": 180, "missing_cells": 0, "duplicate_rows": 0},
        "kpis": [
            {
                "code": "revenue",
                "label": "Revenue",
                "value": 1000,
                "unit": "money",
                "definition": "Total revenue recorded in the period.",
                "formula": "Sum of 'revenue' over the rows in the period.",
                "columns": ["revenue"],
            }
        ],
        "forecast": {"chosen": "linear_trend", "forecast": [], "note": "A projection with a measured error."},
    }
    data = render_report(payload, report_name="Quarterly review", generated_at="2026-12-26 17:00", period="all data")
    assert b"Key figures" in data
    assert b"Data quality" in data
    assert not any(arabic.is_arabic(character) for character in "".join(_mapped_letters(data)))


def test_the_report_remembers_the_language_it_was_made_in(api_client, session, seeded):
    from app.modules.identity.auth import create_organization, create_user

    user = create_user(session, email="lang@data.test", full_name="Lang", password="correct horse battery")
    create_organization(session, name="Lang Co", slug="lang-co", owner=user)
    session.commit()
    login = api_client.post(
        "/api/v1/auth/login", json={"email": "lang@data.test", "password": "correct horse battery"}
    )
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    uploaded = api_client.post(
        "/api/v1/data/datasets",
        headers=headers,
        files={"file": ("s.csv", b"date,item,units,revenue,cost\n2026-01-01,A,2,100,40\n", "text/csv")},
        data={"name": "S"},
    )
    dataset_id = uploaded.json()["id"]
    arabic_report = api_client.post(
        "/api/v1/reports",
        headers={**headers, "Cookie": "dahema_lang=ar"},
        json={"dataset_id": dataset_id, "name": "تقرير عربي"},
    )
    assert arabic_report.status_code == 201, arabic_report.text
    # The language travels with the stored figures.
    from app.modules.data.models import Report

    stored = session.get(Report, uuid.UUID(arabic_report.json()["id"]))
    assert stored.payload["language"] == "ar"
    names = [item["name"] for item in stored.payload["kpis"]]
    assert "الإيرادات" in names, names
    assert "الصفوف في الفترة" in names

    english_report = api_client.post(
        "/api/v1/reports",
        headers={**headers, "Cookie": "dahema_lang=en"},
        json={"dataset_id": dataset_id, "name": "English report"},
    )
    stored_en = session.get(Report, uuid.UUID(english_report.json()["id"]))
    assert stored_en.payload["language"] == "en"
    assert "Revenue" in [item["name"] for item in stored_en.payload["kpis"]]

    pdf = api_client.get(
        f"/api/v1/reports/{arabic_report.json()['id']}/download.pdf", headers=headers
    )
    assert pdf.status_code == 200
    letters = _mapped_letters(pdf.content)
    assert set("جودة البيانات".replace(" ", "")) <= letters
