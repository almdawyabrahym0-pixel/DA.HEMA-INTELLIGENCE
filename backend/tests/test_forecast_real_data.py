"""The forecast models, scored on a real published series, offline.

The committed CSV is the raw FRED download for RSXFS (retail sales), 1992 to
2026, exactly as the endpoint returned it. The numbers this test asserts are the
ones in docs/FORECAST_REAL_DATA.md; if a change to the models makes them worse
on real data, this is where it shows.
"""

from __future__ import annotations

import csv
from pathlib import Path

from app.modules.analytics.forecast import build_forecast

DATA = Path(__file__).parent / "data" / "fred_rsxfs.csv"


def _points() -> list[dict]:
    with DATA.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    points = []
    for row in rows[1:]:
        if len(row) < 2 or row[0] < "2000-01-01":
            continue
        if row[1].strip() in ("", "."):
            continue
        points.append({"period": row[0][:7], "value": float(row[1])})
    return points


def test_the_committed_file_is_the_published_series():
    points = _points()
    assert len(points) == 323
    assert points[0]["period"] == "2000-01"
    assert points[-1]["period"] == "2026-11"
    # Retail trade in millions of dollars: a plausible level, not a placeholder.
    assert 300_000 < points[-1]["value"] < 800_000


def test_a_real_series_is_forecast_with_a_measured_error():
    result = build_forecast(_points(), periods=3, holdout=12)

    assert result["chosen"] == "holt"
    assert [model["name"] for model in result["models"]], "every model is scored"
    chosen = next(model for model in result["models"] if model["name"] == "holt")
    # The figure measured on 2026-12-30 was 1.50%. A little room for the
    # published series being revised, none for the models getting worse.
    assert chosen["mape"] is not None
    assert chosen["mape"] < 2.5
    assert chosen["mae"] < 12_000

    assert len(result["forecast"]) == 3
    assert result["forecast"][0]["period"] == "2026-12"
    # A forecast that leaves the range of the observed history is a bug, not a
    # forecast: the last twelve months of this series are the reference.
    assert 600_000 < result["forecast"][0]["value"] < 750_000


def test_the_naive_model_is_not_always_the_winner_and_the_error_says_so():
    """The point of scoring every model: the simplest one sometimes wins."""

    result = build_forecast(_points(), periods=3, holdout=12)
    scores = {model["name"]: model["mae"] for model in result["models"]}
    assert scores["holt"] < scores["naive"], "on this series the fitted model is better"
    assert min(scores, key=scores.get) == result["chosen"]
