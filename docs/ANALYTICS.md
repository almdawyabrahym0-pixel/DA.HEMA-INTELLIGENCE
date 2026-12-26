# Analytics - KPI layer

Status: first slice delivered. KPIs, period filter, period comparison and a monthly series are
computed from imported rows and shown in the app. Every figure carries its definition, its formula
and the columns it used.

## The rule this module follows

A number is only shown when it was computed from the dataset in front of the user. When the column a
KPI needs is not in the file, the KPI is returned as `available: false` with no value, and the app
shows "Not available" instead of a zero. A zero reads as a measurement; absence does not.

## How a column becomes a KPI input

Columns are mapped to business roles by name, then by type: `date`, `revenue`, `units`, `stock`,
`reorder`, `cost`, `sku`, `region`. The patterns cover English and Arabic names (`مبيعات`, `الكمية`,
`المخزون`, `المنتج`, `مدينة`). A column that matches no role but is numeric becomes a generic measure.

## KPI catalogue

| Code | Name | Definition | Formula |
| --- | --- | --- | --- |
| `rows` | Rows in period | Rows inside the selected period | Count of rows whose date falls between the period start and end |
| `revenue` | Revenue | Total revenue recorded in the period | Sum of the revenue column |
| `units` | Units sold | Total quantity sold | Sum of the units column |
| `revenue_per_unit` | Revenue per unit | Average revenue for each unit sold | Revenue divided by units |
| `stock_on_hand` | Stock on hand | Units held at the end of the period | Each item's value in its latest row inside the period, summed across items |
| `below_reorder` | Items below reorder level | Items whose stock is under their own reorder level | Count of items where the latest stock is less than the latest reorder level |
| `items` | Items covered | Distinct items in the period | Count of distinct item values |
| `gross_profit` | Gross profit | Revenue minus the recorded cost | Sum of revenue minus sum of cost |
| `gross_margin` | Gross margin | Gross profit as a share of revenue | Gross profit divided by revenue, times 100 |

Stock is treated as a level, not a flow: summing it across rows would count the same item twice. That
distinction is enforced in the code and covered by a test.

## Period and comparison

`GET /api/v1/data/datasets/{id}/analytics?start=YYYY-MM-DD&end=YYYY-MM-DD&compare=previous`

- The period is echoed back in the response, so a screenshot always states the window it covers.
- `compare=previous` computes the equally long period immediately before the requested one and adds
  `previous_value` and `change_percent` to each KPI.
- `compare=none` leaves the comparison out.
- A malformed date is refused with a 422 that names the expected format.

## Where the numbers come from

The response names the dataset and the source file (`dataset_name`, `source_file`), and each KPI
lists `columns_used`. The app prints that under the chart, so a reader can trace a figure back to a
file, a column and a formula without asking.

## Executive dashboard

`/executive` is a single page for a decision maker: a dataset selector, a period filter, the full KPI
catalogue with each figure's definition, formula and columns, the monthly trend and the top items by
the file's own text columns, with the source dataset and file printed underneath. It reads the same
analytics endpoint the application uses, so a figure cannot have two different definitions in two
places. Like the rest of the interface it is served by FastAPI with no build step and it is available
in English and Arabic.

## Saved views

A saved view is a name for a dataset plus a period plus the comparison setting, kept per
organisation: `POST /api/v1/data/views`, `GET /api/v1/data/views`, `DELETE /api/v1/data/views/{id}`.
The executive page can save the current filter as a named view and reload it with one click, and the
list only ever shows the caller's own organisation. Migration `57516ec86ce3`.

## Forecasting

`GET /api/v1/data/datasets/{id}/forecast` builds on the monthly series and is documented in
[FORECASTING.md](FORECASTING.md). The executive page shows the forecast table, the range and the score
of every model next to it.

## Drill-down

`GET /api/v1/data/datasets/{id}/rows?limit=50&offset=0&start=YYYY-MM-DD&end=YYYY-MM-DD` returns the
rows a figure was computed from, in file order, with the same period filter the KPI used. The
response carries the column names, the total number of matching rows and the requested page. In the
app, clicking a KPI card opens that table with the count in its heading, so a reader can check a
number instead of trusting it. A KPI that is unavailable is not clickable, because there is nothing
behind it.

## Tests

Endpoint tests: KPI values on a known file, definitions and formulas present on every KPI, the
period filter, the previous-period comparison with its exact window, comparison switched off, an
unavailable KPI staying empty rather than zero, the monthly series, a malformed date refused, and
organisation scoping. Plus the margin tests and five drill-down tests: the rows behind a KPI, pagination
that keeps the total, the period filter, a malformed date refused, and organisation scoping.

## Not built yet

- Cost per unit and contribution margin after variable costs (only gross profit and gross margin exist).
- Sharing a saved query with another person. (Reports export to CSV, XLSX and PDF; a saved query
  does not export on its own.)
- Forecasts and purchase plans are separate modules: they are built and they run from the
  Planning and Decisions pages, not from this one.
