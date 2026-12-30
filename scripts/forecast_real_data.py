"""Score the forecast models on real, published monthly series.

The synthetic data in the test suite proves the arithmetic. It does not prove
that a forecast of real numbers is worth reading. This script takes monthly
series published by the Federal Reserve Bank of St. Louis (FRED), which are
free, public and documented, and scores the same models the product ships
against months they never saw.

    python scripts/forecast_real_data.py            # fetch, score, print
    python scripts/forecast_real_data.py --markdown # the table for the docs

Source: FRED, https://fred.stlouisfed.org/series/<ID>. The CSV endpoint
`https://fred.stlouisfed.org/graph/fredgraph.csv?id=<ID>` needs no key. Each
series is fetched whole, cut to the months from 2000 onwards, and the last
twelve months are held out: the model is fitted on everything before them and
scored on the year it did not see.
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
import urllib.request
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from app.modules.analytics.forecast import build_forecast  # noqa: E402

SERIES = [
    ("RSXFS", "Advance Retail Sales: Retail Trade, monthly, millions of dollars"),
    ("INDPRO", "Industrial Production Index, monthly, index 2017=100"),
    ("PAYEMS", "All Employees, Total Nonfarm, monthly, thousands of persons"),
    ("UMCSENT", "University of Michigan: Consumer Sentiment, monthly, index"),
]

START = "2000-01-01"
HOLDOUT = 12
URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"


def fetch(series: str) -> list[dict]:
    """The whole series as month points, missing months dropped."""

    with urllib.request.urlopen(URL.format(series=series), timeout=30) as response:
        text = response.read().decode("utf-8")
    reader = csv.reader(io.StringIO(text))
    header = next(reader)
    points = []
    for row in reader:
        if len(row) < 2 or row[0] < START:
            continue
        raw = row[1].strip()
        if raw in ("", "."):
            continue
        points.append({"period": row[0][:7], "value": float(raw)})
    return points


def score(series: str, description: str, points: list[dict]) -> dict:
    result = build_forecast(points, periods=3, holdout=HOLDOUT)
    chosen = next(
        (model for model in result["models"] if model["name"] == result["chosen"]), None
    )
    return {
        "series": series,
        "description": description,
        "months": len(points),
        "first": points[0]["period"],
        "last": points[-1]["period"],
        "chosen": result["chosen"],
        "mae": chosen["mae"] if chosen else None,
        "mape": chosen["mape"] if chosen else None,
        "forecast": result["forecast"],
        "models": result["models"],
        "note": result["note"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--markdown", action="store_true", help="print the table for the docs")
    args = parser.parse_args()

    rows = [score(series, description, fetch(series)) for series, description in SERIES]
    if args.markdown:
        print("| Series | Months | From | To | Chosen model | MAE | MAPE |")
        print("| --- | --- | --- | --- | --- | --- | --- |")
        for row in rows:
            mape = f"{row['mape']:.2f}%" if row["mape"] is not None else "n/a"
            print(
                f"| `{row['series']}` | {row['months']} | {row['first']} | {row['last']} "
                f"| {row['chosen']} | {row['mae']:.2f} | {mape} |"
            )
        return 0

    for row in rows:
        print(f"\n{row['series']} - {row['description']}")
        print(f"  {row['months']} months, {row['first']} to {row['last']}")
        for model in row["models"]:
            mape = f"{model['mape']:.2f}%" if model["mape"] is not None else "n/a"
            print(f"    {model['name']:<15} MAE {model['mae']:>12,.2f}  MAPE {mape:>8}")
        print(f"  chosen: {row['chosen']}")
        for point in row["forecast"]:
            print(f"    {point['period']}: {point['value']:,.2f}")
        if row["note"]:
            print(f"  note: {row['note']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
