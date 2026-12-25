"""Monthly forecasting with honest accuracy measurement.

Three models, all free and dependency-free:

* ``naive`` - the last observed value, repeated;
* ``seasonal_naive`` - the value from the same month one cycle earlier;
* ``linear_trend`` - a least-squares straight line through the observed months;
* ``holt`` - exponential smoothing with a level and a trend, its two weights
  chosen by one-step error on the training window;
* ``regression`` - least squares on a straight line plus a month-of-year
  adjustment, which falls back to the straight line when there is not a full
  cycle of history to estimate the adjustment from.

Every model reports the parameters it was fitted with, so a score can be
reproduced instead of taken on trust.

Every model is scored on a holdout window: the last ``holdout`` months are
hidden from the model, the model predicts them, and the error is measured
against what actually happened. The winner is the model with the lowest mean
absolute error on that holdout, not the model that looks nicest. If there is not
enough history to hold anything out, the response says so instead of inventing a
forecast.
"""

from __future__ import annotations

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


def _seasonal_naive(
    values: Sequence[float],
    horizon: int,
    season: int,
    season_length: int | None = None,
) -> list[float]:
    """The value from the same month one cycle earlier.

    The model registry reports its season length as a parameter, and the
    parameters are passed back into the model as keywords. This signature did
    not accept the keyword it is given, so every forecast with enough history
    for a full cycle - any dataset with thirteen periods or more - raised a
    TypeError and the page showed "Unexpected server error".
    """

    season = season_length or season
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


def _holt(values: Sequence[float], horizon: int, season: int, alpha: float = 0.5, beta: float = 0.3) -> list[float]:
    """Holt's linear exponential smoothing: a level and a trend, both smoothed.

    ``alpha`` weights the newest observation in the level, ``beta`` the newest
    change in the trend. Both are chosen by :func:`_holt_params` rather than
    guessed, and the chosen pair is reported with the score.
    """

    if len(values) < 2:
        return [values[-1]] * horizon
    level = values[0]
    trend = values[1] - values[0]
    for value in values[1:]:
        previous_level = level
        level = alpha * value + (1 - alpha) * (level + trend)
        trend = beta * (level - previous_level) + (1 - beta) * trend
    return [level + (step + 1) * trend for step in range(horizon)]


# The parameter search is a grid of one-step errors, so its cost grows with the
# square of the window. A daily series used to hand it 700 points, which took
# tens of seconds and the request died before the forecast came back. The most
# recent window is what the weights should follow anyway.
HOLT_SEARCH_WINDOW = 36


def _holt_params(train: Sequence[float]) -> dict[str, float]:
    """Pick alpha and beta by one-step error on the training window."""

    train = list(train)[-HOLT_SEARCH_WINDOW:]
    best = (0.5, 0.3)
    best_error = None
    for alpha in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
        for beta in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
            error = 0.0
            for index in range(2, len(train) + 1):
                predicted = _holt(train[:index], 1, SEASON_LENGTH, alpha, beta)[0]
                error += abs(train[index - 1] - predicted)
            if best_error is None or error < best_error:
                best_error = error
                best = (alpha, beta)
    return {"alpha": best[0], "beta": best[1]}


def _solve(matrix: list[list[float]], vector: list[float]) -> list[float] | None:
    """Gaussian elimination with partial pivoting, or None if it is singular."""

    size = len(vector)
    augmented = [row[:] + [vector[index]] for index, row in enumerate(matrix)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1e-12:
            return None
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        divisor = augmented[column][column]
        augmented[column] = [value / divisor for value in augmented[column]]
        for row in range(size):
            if row == column:
                continue
            factor = augmented[row][column]
            if factor:
                augmented[row] = [
                    value - factor * base for value, base in zip(augmented[row], augmented[column])
                ]
    return [augmented[index][size] for index in range(size)]


def _regression(values: Sequence[float], horizon: int, season: int, months: Sequence[int] | None = None) -> list[float]:
    """Least squares on a straight line plus a month-of-year adjustment.

    With fewer than a full cycle of history there is nothing to estimate a
    seasonal adjustment from, so it falls back to the straight line. That is
    reported as ``seasonal: false`` in the model's parameters.
    """

    n = len(values)
    if n < 2:
        return [values[-1]] * horizon
    use_season = months is not None and len(months) == n and n >= SEASON_LENGTH + 2
    if not use_season:
        return _linear_trend(values, horizon, season)

    base_month = int(months[0])
    features: list[list[float]] = []
    for index in range(n):
        row = [1.0, float(index)]
        for month in range(12):
            if month == base_month % 12:
                continue
            row.append(1.0 if int(months[index]) % 12 == month else 0.0)
        features.append(row)

    width = len(features[0])
    matrix = [[0.0] * width for _ in range(width)]
    vector = [0.0] * width
    for row, target in zip(features, values):
        for i in range(width):
            vector[i] += row[i] * target
            for j in range(width):
                matrix[i][j] += row[i] * row[j]
    coefficients = _solve(matrix, vector)
    if coefficients is None:
        return _linear_trend(values, horizon, season)

    output = []
    for step in range(horizon):
        index = n + step
        month = (int(months[-1]) + step + 1) % 12
        row = [1.0, float(index)]
        for candidate in range(12):
            if candidate == base_month % 12:
                continue
            row.append(1.0 if month == candidate else 0.0)
        output.append(sum(coefficient * value for coefficient, value in zip(coefficients, row)))
    return output


MODELS: dict[str, tuple[Callable[..., list[float]], Callable[[Sequence[float]], dict[str, Any]]]] = {
    "naive": (_naive, lambda train: {}),
    "seasonal_naive": (_seasonal_naive, lambda train: {"season_length": SEASON_LENGTH}),
    "linear_trend": (_linear_trend, lambda train: {}),
    "holt": (_holt, _holt_params),
    "regression": (
        _regression,
        lambda train: {"seasonal": len(train) >= SEASON_LENGTH + 2, "season_length": SEASON_LENGTH},
    ),
}


def _month_of(label: str) -> int:
    """The month number of a YYYY-MM label, or 0 when it is not one."""

    parts = str(label).split("-")
    if len(parts) < 2:
        return 0
    try:
        return int(parts[1])
    except ValueError:
        return 0


def _error(actual: Sequence[float], predicted: Sequence[float]) -> tuple[float, float | None]:
    if not actual:
        return 0.0, None
    absolute = [abs(a - p) for a, p in zip(actual, predicted)]
    mae = sum(absolute) / len(absolute)
    percent = [
        abs(a - p) / abs(a) * 100 for a, p in zip(actual, predicted) if a not in (0, None)
    ]
    return round(mae, 2), round(sum(percent) / len(percent), 1) if percent else None


def to_months(labels: Sequence[str], values: Sequence[float]) -> tuple[list[str], list[float]]:
    """Roll a series finer than a month up to months, summing each month.

    The forecast is a monthly one: the models use a twelve-month season and the
    labels it emits are months. A dataset whose rows fall on single days used to
    be handed to those models as one point per day, which is both the wrong
    season and hundreds of points of work.
    """

    totals: dict[str, float] = {}
    order: list[str] = []
    for label, value in zip(labels, values):
        key = str(label)[:7]
        if key not in totals:
            totals[key] = 0.0
            order.append(key)
        totals[key] += value
    return order, [totals[key] for key in order]


def build_forecast(
    points: Sequence[dict[str, Any]],
    *,
    periods: int = DEFAULT_PERIODS,
    holdout: int = DEFAULT_HOLDOUT,
) -> dict[str, Any]:
    """Score the models on a holdout window and forecast the next months."""

    series = [(str(point["period"]), float(point["value"])) for point in points if point.get("value") is not None]
    if any(len(label) > 7 for label, _ in series):
        rolled_labels, rolled_values = to_months(
            [label for label, _ in series], [value for _, value in series]
        )
        series = list(zip(rolled_labels, rolled_values))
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
    for name, (model, parameters_for) in MODELS.items():
        if name == "seasonal_naive" and len(values) < SEASON_LENGTH + 1:
            continue
        parameters = parameters_for(train)
        if name == "regression":
            months = [_month_of(label) for label in labels[:-holdout]]
            predicted = model(train, holdout, SEASON_LENGTH, months=months)
        else:
            predicted = model(train, holdout, SEASON_LENGTH, **parameters)
        mae, mape = _error(actual, predicted)
        scores.append({"name": name, "mae": mae, "mape": mape, "parameters": parameters})
    if not scores:
        base["note"] = "There is not enough history to score any model."
        return base

    best = min(scores, key=lambda item: item["mae"])
    base["models"] = scores
    base["chosen"] = best["name"]

    chosen_fit, chosen_parameters = MODELS[best["name"]]
    if best["name"] == "regression":
        future = chosen_fit(values, periods, SEASON_LENGTH, months=[_month_of(label) for label in labels])
        backtest = chosen_fit(train, holdout, SEASON_LENGTH, months=[_month_of(label) for label in labels[:-holdout]])
    else:
        future = chosen_fit(values, periods, SEASON_LENGTH, **best["parameters"])
        backtest = chosen_fit(train, holdout, SEASON_LENGTH, **best["parameters"])

    residuals = [abs(a - p) for a, p in zip(actual, backtest)]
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
