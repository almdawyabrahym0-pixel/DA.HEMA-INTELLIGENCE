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
