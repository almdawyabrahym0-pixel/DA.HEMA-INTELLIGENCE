"""The forecasting centre: five models, scored the same way, and a registry.

The rules: every model is scored on the same holdout window, every model reports
the parameters it was fitted with, and the fit is recorded so a forecast can be
explained afterwards.
"""

from __future__ import annotations

import pytest

from app.modules.analytics.forecast import MODELS, build_forecast


def _series(values):
    return [{"period": f"2026-{month:02d}", "value": value} for month, value in enumerate(values, start=1)]


def test_every_model_reports_its_parameters():
    out = build_forecast(_series([100 + 5 * step for step in range(12)]))
    assert out["models"], "a series long enough must be scored"
    for score in out["models"]:
        assert "parameters" in score, score["name"]
    holt = [score for score in out["models"] if score["name"] == "holt"][0]
    assert 0 < holt["parameters"]["alpha"] <= 1
    assert 0 < holt["parameters"]["beta"] <= 1


def test_holt_tracks_a_straight_line_better_than_naive():
    out = build_forecast(_series([100 + 5 * step for step in range(12)]))
    scores = {score["name"]: score["mae"] for score in out["models"]}
    assert scores["holt"] < scores["naive"]


def test_regression_matches_a_straight_line_with_no_error():
    out = build_forecast(_series([100 + 5 * step for step in range(12)]))
    scores = {score["name"]: score["mae"] for score in out["models"]}
    assert scores["regression"] == pytest.approx(0.0, abs=0.01)


def test_the_regression_says_when_it_could_not_estimate_a_season():
    out = build_forecast(_series([100 + 5 * step for step in range(12)]))
    regression = [score for score in out["models"] if score["name"] == "regression"][0]
    assert regression["parameters"]["seasonal"] is False, "12 points cannot fit a trend and 12 seasons"


def test_the_chosen_model_is_the_one_with_the_lowest_measured_error():
    out = build_forecast(_series([100, 120, 90, 140, 110, 160, 130, 180, 150, 200, 170, 220]))
    best = min(score["mae"] for score in out["models"])
    chosen = [score for score in out["models"] if score["name"] == out["chosen"]][0]
    assert chosen["mae"] == best


def test_a_short_series_gets_a_reason_not_a_forecast():
    out = build_forecast(_series([100, 110, 120]))
    assert out["forecast"] == []
    assert out["note"] and "history" in out["note"]


def test_all_five_models_are_registered():
    assert set(MODELS) == {"naive", "seasonal_naive", "linear_trend", "holt", "regression"}


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    from app.modules.identity.auth import create_organization, create_user

    user = create_user(
        session, email="forecast@data.test", full_name="Forecast", password="correct horse battery"
    )
    create_organization(session, name="Forecast Co", slug="forecast-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "forecast@data.test", "password": "correct horse battery"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def _monthly_csv() -> bytes:
    lines = ["date,item,units,revenue"]
    for month in range(1, 13):
        lines.append(f"2026-{month:02d}-01,A,{month},{100 + 10 * month}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def test_a_forecast_records_every_fit_in_the_registry(api_client, owner_headers):
    dataset = api_client.post(
        "/api/v1/data/datasets",
        headers=owner_headers,
        files={"file": ("monthly.csv", _monthly_csv(), "text/csv")},
        data={"name": "Monthly"},
    ).json()
    forecast = api_client.get(
        "/api/v1/data/datasets/%s/forecast" % dataset["id"], headers=owner_headers
    )
    assert forecast.status_code == 200, forecast.text
    body = forecast.json()
    assert body["models"], "the forecast must score the models"

    registry = api_client.get("/api/v1/analytics/forecasts", headers=owner_headers).json()
    assert registry["count"] == len(body["models"])
    models = {item["model"] for item in registry["fits"]}
    assert {"holt", "regression"} <= models
    chosen = [item for item in registry["fits"] if item["chosen"]]
    assert len(chosen) == 1
    assert chosen[0]["model"] == body["chosen"]
    for item in registry["fits"]:
        assert item["fitted_at"]


def test_thirteen_months_of_history_can_be_forecast():
    """The smallest series with a full cycle used to crash.

    The registry reports ``season_length`` for the seasonal-naive model and the
    parameters are passed back into the model as keywords, but the function did
    not accept that keyword. Every dataset with thirteen periods or more raised
    a TypeError, and the page answered "Unexpected server error".
    """

    from app.modules.analytics.forecast import build_forecast

    points = [{"period": "2025-%02d" % month, "value": 100.0 + month} for month in range(1, 14)]
    result = build_forecast(points, periods=3, holdout=3)
    names = [model["name"] for model in result["models"]]
    assert "seasonal_naive" in names, "a full cycle of history must score the seasonal model"
    assert result["chosen"], "a winner must be chosen once the models can be scored"
    assert len(result["forecast"]) == 3


def test_a_daily_dataset_is_forecast_by_month():
    """A daily dataset used to be handed to the models as one point per day."""

    import datetime

    from app.modules.analytics.forecast import build_forecast

    start = datetime.date(2024, 1, 1)
    points = [
        {"period": (start + datetime.timedelta(days=offset)).isoformat(), "value": 500.0 + offset % 7}
        for offset in range(730)
    ]
    result = build_forecast(points, periods=3, holdout=3)
    assert len(result["history"]) == 24, "two years of days is twenty-four months"
    assert all(len(point["period"]) == 7 for point in result["history"])
    assert result["chosen"]
    assert [point["period"] for point in result["forecast"]] == ["2026-01", "2026-02", "2026-03"]


def test_a_long_history_forecasts(api_client, owner_headers):
    lines = ["date,item,units,revenue"]
    for month in range(1, 25):
        year = 2025 + (month - 1) // 12
        lines.append(f"{year}-{(month-1)%12+1:02d}-01,A,{month},{100 + 10 * month}")
    body = ("\n".join(lines) + "\n").encode()
    dataset = api_client.post(
        "/api/v1/data/datasets",
        headers=owner_headers,
        files={"file": ("long.csv", body, "text/csv")},
        data={"name": "Long"},
    ).json()
    r = api_client.get("/api/v1/data/datasets/%s/forecast" % dataset["id"], headers=owner_headers)
    print("STATUS", r.status_code, r.text[:400])
    assert r.status_code == 200


def test_a_non_finite_number_never_reaches_the_page():
    """JSON has no NaN: one in a fitted parameter used to raise after the handler
    had returned, and the page answered "Unexpected server error"."""
    from app.api.routes.data import _finite

    cleaned = _finite({"a": float("nan"), "b": [1.0, float("inf")], "c": {"d": float("-inf")}})
    assert cleaned == {"a": None, "b": [1.0, None], "c": {"d": None}}
