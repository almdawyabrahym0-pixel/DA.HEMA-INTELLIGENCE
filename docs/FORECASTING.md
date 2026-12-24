# Forecasting

Status: first slice delivered. Monthly forecasts on imported sales or inventory data, with every
model scored on data it never saw while fitting.

## What it does

`GET /api/v1/data/datasets/{id}/forecast?periods=3&holdout=3`

The endpoint takes the dataset's monthly series (the same series the analytics layer builds), hides
the last `holdout` months, fits each model on the rest, predicts the hidden months, and measures the
error. The model with the lowest mean absolute error on that holdout is used to forecast the next
`periods` months. The response contains the history, every model's score, the chosen model, the
forecast with a range, and a note.

## The models

| Model | What it assumes | Why it is here |
| --- | --- | --- |
| `naive` | Tomorrow looks like today | The honest baseline. Any model that cannot beat it is not worth using |
| `seasonal_naive` | This month looks like the same month a year ago | Needs at least 13 months; skipped when the history is shorter |
| `linear_trend` | The level moves along a straight line | The simplest model that captures growth or decline |

All three are implemented in plain Python with no dependency, so the product keeps working offline
and costs nothing.

## Accuracy, stated as accuracy

- The error is measured on the holdout window, never on the data the model was fitted on.
- Both mean absolute error and mean absolute percentage error are reported per model, so a reader can
  see how wrong each one was in units and in percent.
- The range shown next to each forecast point is the forecast value plus or minus 1.96 times the mean
  absolute error of the chosen model on the holdout. It is a band, not a promise.
- The interface and the API both say, in words, that a forecast is a projection with a measured
  error and not a fact.
- With fewer than six months of history the response carries no forecast at all and says how many
  months it has. It does not extrapolate from two points.

## What this is not

- It is not a demand-planning engine. Seasonality is handled by one model only, and only when a full
  year of history exists.
- There are no confidence intervals from a statistical model, no exogenous variables (price,
  promotions, weather) and no per-item hierarchy: the forecast is at the dataset level, on the
  measure column the analytics layer selected.
- Nothing here has been validated against a real company's history. The tests validate the
  arithmetic on synthetic series where the right answer is known.

## Tests

- A perfectly straight nine-month series: the trend model is chosen, the forecast continues the line
  at 1,900 / 2,000 / 2,100, and its measured error is zero.
- A two-month file: no forecast, no chosen model, and a note saying how much history is needed.
- Organisation scoping: another organisation gets 404.
