# The forecast models, scored on real published data

The suite fits the models on synthetic series, which proves the arithmetic and
nothing about whether a forecast of real numbers is worth reading. This page is
the other half: the models shipped in `backend/app/modules/analytics/forecast.py`
scored on monthly series published by the Federal Reserve Bank of St. Louis
(FRED), against twelve months they never saw while fitting.

Run it yourself:

```bash
python scripts/forecast_real_data.py            # fetch, score, print
python scripts/forecast_real_data.py --markdown # the table below
```

## Method

- Source: FRED, `https://fred.stlouisfed.org/series/<ID>`, read through the CSV
  endpoint `https://fred.stlouisfed.org/graph/fredgraph.csv?id=<ID>`, which needs
  no key and no account. The series are free and public.
- Window: every month from 2000-01 to the newest published month, with missing
  months dropped. That is 323 months for each of the four series.
- Scoring: the last **12** months are held out. Every model is fitted on the
  preceding 311 months, predicts the held-out year, and is scored by mean
  absolute error (MAE) and mean absolute percentage error (MAPE) on that year.
- The model named below is the one the product would choose, because it is the
  one with the lowest measured MAE on the holdout - not the one that looks best.

## Result, measured 2026-12-30

| Series | Months | From | To | Chosen model | MAE | MAPE |
| --- | --- | --- | --- | --- | --- | --- |
| `RSXFS` | 323 | 2000-01 | 2026-11 | holt | 9370.04 | 1.50% |
| `INDPRO` | 323 | 2000-01 | 2026-11 | linear_trend | 0.51 | 0.50% |
| `PAYEMS` | 323 | 2000-01 | 2026-11 | naive | 398.17 | 0.30% |
| `UMCSENT` | 323 | 2000-01 | 2026-11 | naive | 2.95 | 5.70% |

What each series is:

- `RSXFS` - Advance Retail Sales: Retail Trade, monthly, millions of dollars.
- `INDPRO` - Industrial Production Index, monthly, index 2017 = 100.
- `PAYEMS` - All Employees, Total Nonfarm, monthly, thousands of persons.
- `UMCSENT` - University of Michigan: Consumer Sentiment, monthly, index.

Every model's score for every series, which is what the chooser sees:

| Series | naive | seasonal_naive | linear_trend | holt | regression |
| --- | --- | --- | --- | --- | --- |
| `RSXFS` MAE | 21,126.67 | 29,389.50 | 62,764.89 | **9,370.04** | 62,805.66 |
| `INDPRO` MAE | 1.29 | 0.98 | **0.51** | 2.01 | 0.56 |
| `PAYEMS` MAE | **398.17** | 412.92 | 4,087.14 | 506.41 | 4,087.17 |
| `UMCSENT` MAE | **2.95** | 7.94 | 20.49 | 10.02 | 20.57 |

## What the numbers actually say

- **A forecast is only as good as the series is regular.** Retail sales moved
  about 1.5% a month off the model, industrial production about 0.5%. Consumer
  sentiment moved 5.7%, and the linear models missed it by 40%: a series that
  turns on events is not a series a straight line can follow. The product prints
  the error beside the forecast for exactly this reason.
- **The winner is not always the clever model.** On employment and sentiment the
  naive forecast - last month's value, repeated - beat every fitted model. A
  product that always showed "the advanced model" would be showing the worse
  forecast.
- **Twelve months of holdout is a hard test.** These are not three months of
  easy extrapolation; a full year is held out, including the level shifts in it.

## Reproducing it without the network

`backend/tests/data/fred_rsxfs.csv` is the raw `RSXFS` download, committed as it
came. `backend/tests/test_forecast_real_data.py` runs the same forecast on that
file offline and asserts the chosen model and an error bound, so a change that
quietly makes the models worse on real data fails the suite rather than only the
script.
