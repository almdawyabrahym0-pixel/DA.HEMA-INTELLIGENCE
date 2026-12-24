"""Monthly forecasting with honest accuracy measurement.

Three models, all free and dependency-free:

* ``naive`` - the last observed value, repeated;
* ``seasonal_naive`` - the value from the same month one cycle earlier;
* ``linear_trend`` - a least-squares straight line through the observed months.

Every model is scored on a holdout window: the last ``holdout`` months are
hidden from the model, the model predicts them, and the error is measured
against what actually happened. The winner is the model with the lowest mean
absolute error on that holdout, not the model that looks nicest. If there is not
enough history to hold anything out, the response says so instead of inventing a
forecast.
"""

from __future__ import annotations

import math
from statistics import mean
from typing import Any, Callable, Sequence

MIN_POINTS = 6
DEFAULT_HOLDOUT = 3
DEFAULT_PERIODS = 3
SEASON_LENGTH = 12


def next_periods(last_period: str, count: int) -> list[str]:
    """The next ``count`` month labels after ``last_period`` (YYYY-MM)."""

    year, month = (int(part) for part in last_period.split("-")[:2])
    labels: list[str] = []
    for _ in range(count):
        month += 1
        if month > 12:
            month = 1
            year += 1
        labels.append(f"{year:04d}-{month:02d}")
    return labels


def _naive(values: Sequence[float], horizon: int, season: int) -> list[float]:
    return [values[-1]] * horizon


def _seasonal_naive(values: Sequence[float], horizon: int, season: int) -> list[float]:
    output: list[float] = []
    for step in range(horizon):
        index = len(values) - season + step
        while index < 0:
            index += season
        output.append(values[index % len(values)])
    return output


def _linear_trend(values: Sequence[float], horizon: int, season: int) -> list[float]:
    n = len(values)
    xs = list(range(n))
    mean_x = mean(xs)
    mean_y = mean(values)
    denominator = sum((x - mean_x) ** 2 for x in xs)
    if denominator == 0:
        return [values[-1]] * horizon
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, values)) / denominator
    intercept = mean_y - slope * mean_x
    return [intercept + slope * (n + step) for step in range(horizon)]


MODELS: dict[str, Callable[[Sequence[float], int, int], list[float]]] = {
    "naive": _naive,
    "seasonal_naive": _seasonal_naive,
    "linear_trend": _linear_trend,
}


def _error(actual: Sequence[float], predicted: Sequence[float]) -> tuple[float, float | None]:
    if not actual:
        return 0.0, None
    absolute = [abs(a - p) for a, p in zip(actual, predicted)]
    mae = sum(absolute) / len(absolute)
    percent = [
        abs(a - p) / abs(a) * 100 for a, p in zip(actual, predicted) if a not in (0, None)
    ]
    return round(mae, 2), round(sum(percent) / len(percent), 1) if percent else None


def build_forecast(
    points: Sequence[dict[str, Any]],
    *,
    periods: int = DEFAULT_PERIODS,
    holdout: int = DEFAULT_HOLDOUT,
) -> dict[str, Any]:
    """Score the models on a holdout window and forecast the next months."""

    series = [(str(point["period"]), float(point["value"])) for point in points if point.get("value") is not None]
    labels = [label for label, _ in series]
    values = [value for _, value in series]

    base: dict[str, Any] = {
        "history": [{"period": label, "value": round(value, 2)} for label, value in series],
        "models": [],
        "chosen": None,
        "forecast": [],
        "periods": periods,
        "holdout": holdout,
        "note": None,
    }

    if len(values) < MIN_POINTS:
        base["note"] = (
            f"At least {MIN_POINTS} months of history are needed to measure a forecast. "
            f"This dataset has {len(values)}."
        )
        return base

    holdout = max(1, min(holdout, len(values) - 3))
    train = values[:-holdout]
    actual = values[-holdout:]

    scores: list[dict[str, Any]] = []
    for name, model in MODELS.items():
        if name == "seasonal_naive" and len(values) < SEASON_LENGTH + 1:
            continue
        predicted = model(train, holdout, SEASON_LENGTH)
        mae, mape = _error(actual, predicted)
        scores.append({"name": name, "mae": mae, "mape": mape})
    if not scores:
        base["note"] = "There is not enough history to score any model."
        return base

    best = min(scores, key=lambda item: item["mae"])
    base["models"] = scores
    base["chosen"] = best["name"]

    chosen_model = MODELS[best["name"]]
    future = chosen_model(values, periods, SEASON_LENGTH)

    residuals = [
        abs(a - p)
        for a, p in zip(actual, chosen_model(train, holdout, SEASON_LENGTH))
    ]
    spread = 1.96 * (sum(residuals) / len(residuals)) if residuals else 0.0

    forecast_labels = next_periods(labels[-1], periods)
    base["forecast"] = [
        {
            "period": label,
            "value": round(value, 2),
            "low": round(value - spread, 2),
            "high": round(value + spread, 2),
        }
        for label, value in zip(forecast_labels, future)
    ]
    base["note"] = (
        "A forecast is a projection with a measured error, not a fact. The model was chosen by "
        f"its error on the last {holdout} months, which it never saw while fitting."
    )
    return base
