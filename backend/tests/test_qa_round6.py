"""The report PDF reads like the page: same numbers, same words, same language.

Every test here pins something the live Arabic report printed wrong (final
review, PDF pass):

* money printed as ``2047724.64`` while the page said ``2,047,724.64``;
* a quality score printed as ``100.0`` while the page said ``100``;
* the forecast note stayed in English inside an Arabic report;
* a model was named by its code instead of its words.
"""

from __future__ import annotations

from app.modules.reports.pdf import (
    LABELS,
    _figure,
    _localised_note,
    _model_name,
    _plain,
    render_report,
)

EN = LABELS["en"]
AR = LABELS["ar"]

MONEY_PAYLOAD = {
    "language": "en",
    "dataset_name": "qa-num",
    "source_file": "qa-num.csv",
    "quality": {"score": 100.0, "rows": 2, "missing_cells": 0, "duplicate_rows": 0},
    "kpis": [
        {
            "code": "revenue",
            "label": "Revenue",
            "value": 2047724.64,
            "unit": "money",
            "definition": "Everything invoiced in the period.",
            "formula": "Sum of revenue.",
            "columns": "revenue",
        }
    ],
    "forecast": {"forecast": [], "models": [], "chosen": None, "note": None},
}


def test_money_carries_thousands_separators_like_the_page():
    assert _figure(2047724.64, "money", EN) == "2,047,724.64"
    assert _figure(2047724.64, "money", AR) == "2,047,724.64"
    # A whole number keeps no tail, and a small one is unchanged.
    assert _figure(100.0, "money", EN) == "100"
    assert _figure(390, "money", EN) == "390"


def test_a_quality_score_is_written_as_the_page_writes_it():
    assert _plain(100.0, EN) == "100"
    assert _plain(99.5, EN) == "99.50"
    assert _plain(None, EN) == "not recorded"


def test_the_rendered_report_prints_the_separated_total_and_the_whole_score():
    data = render_report(
        MONEY_PAYLOAD, report_name="qa-num report", generated_at="2026-12-26 19:54", period="all data"
    )
    assert b"2,047,724.64" in data
    assert b"2047724.64" not in data
    assert b"Quality score 100 " in data
    assert b"100.0" not in data


def test_the_forecast_note_is_written_in_the_reports_language():
    short = (
        "At least 6 months of history are needed to measure a forecast. This dataset has 1."
    )
    assert _localised_note(short, AR) == (
        "محتاجين 6 شهر تاريخ على الأقل عشان نقيس توقّع. البيانات دي فيها 1."
    )
    assert _localised_note("There is not enough history to score any model.", AR) == (
        "مفيش تاريخ كفاية عشان نقيّم أي موديل."
    )
    projection = (
        "A forecast is a projection with a measured error, not a fact. The model was chosen "
        "by its error on the last 3 months, which it never saw while fitting."
    )
    assert "3 شهر" in _localised_note(projection, AR)
    # English stays English, and a sentence the engine did not write is left alone.
    assert _localised_note(short, EN) == short
    assert _localised_note("Something else entirely.", AR) == "Something else entirely."


def test_an_arabic_report_carries_no_english_forecast_note():
    payload = dict(MONEY_PAYLOAD)
    payload["language"] = "ar"
    payload["forecast"] = {
        "forecast": [],
        "models": [],
        "chosen": None,
        "note": "At least 6 months of history are needed to measure a forecast. This dataset has 1.",
    }
    data = render_report(
        payload, report_name="تقرير", generated_at="2026-12-26 19:54", period="all data"
    )
    assert b"At least 6 months of history" not in data


def test_a_model_is_named_in_words_not_by_its_code():
    assert _model_name("holt", AR) == "تمهيد أسي (مستوى واتجاه)"
    assert _model_name("linear_trend", AR) == "خط اتجاه مستقيم"
    assert _model_name("regression", EN) == "Straight line plus month of year"
    # An unknown name is passed through rather than swallowed.
    assert _model_name("something_new", EN) == "something_new"
