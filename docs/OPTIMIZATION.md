# Optimisation

## What it solves

One question, answered honestly: **how much of each item's shortfall should we buy, given a cash budget and a storage limit, to earn the most gross margin?**

For every item in the dataset the engine computes:

- expected demand: the quantity sold in the file, multiplied by the periods setting (default one);
- the shortfall: expected demand minus the last stock figure recorded for that item, never below zero;
- the unit cost (cost ÷ units) and the unit price (revenue ÷ units), so the margin of one unit.

It then maximises total margin over the shortfall quantities, subject to:

- **budget**: total spend ≤ the budget you enter;
- **storage limit**: total units ≤ the limit you enter;
- **per item**: quantity ≤ that item's shortfall.

That is a linear programme, solved by `backend/app/modules/optimization/simplex.py`: a
single-phase primal simplex with Bland's rule, written for this project, with no
third-party dependency. Slack variables give a feasible starting basis because
every right-hand side is non-negative.

## What the answer contains

| Field | Meaning |
| --- | --- |
| `status` | `optimal`, `unbounded` or `iteration_limit`. Quantities are only proposed when it is `optimal` |
| `objective` | The value the solver reached |
| `plan_margin`, `plan_spend` | The same figures recomputed on the plan rounded down to whole units |
| `binding_constraints` | Which of budget and storage limit were actually used up |
| `allocation` | Item, quantity, unit cost, cost, margin and shortfall per line |
| `sensitivity` | What 10% more budget, and 10% more storage, would add to the margin |
| `demand_basis`, `note` | How demand was derived, and the reminder that this is a recommendation, not an order |

The plan is rounded down to whole units and then re-scored, so the margin you
see is the margin of the quantities you would actually order, not the
fractional optimum.

## Refusals

The engine refuses rather than guessing:

- no `sku`, `units`, `revenue`, `cost` or `stock` column: `missing_role`, naming the missing role;
- no rows: `no_rows`;
- every item already stocked, or no positive margin: `nothing_to_buy`;
- a budget or limit that is not positive: `invalid_budget` / `invalid_capacity`.

## Endpoint

`POST /api/v1/optimize` with `{dataset_id, budget, capacity, periods}` needs
`optimization.run` (owner, administrator, analyst). Every run is audited as
`optimization.run` with its status, objective and item count.

## What is not built

- Integer programming. Quantities are the continuous optimum rounded down, which is why the plan can leave a little budget unspent.
- Multi-period plans, lead times, supplier minimum order quantities, and shelf-life constraints.
- Any other objective than gross margin.
