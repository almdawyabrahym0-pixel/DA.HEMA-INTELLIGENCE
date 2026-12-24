"""Optimisation: how much of each shortfall to cover, given a budget and a limit.

The model is deliberately small and explainable. For every item it computes the
quantity needed to cover one period of expected demand (demand minus stock, never
below zero), the margin of one unit, and the cost of one unit. It then maximises
total margin subject to a cash budget and a storage limit, with the shortfall as
the ceiling on each item. That is a linear programme, solved by the simplex in
``simplex.py`` with no third-party dependency.

The result is honest about itself: the solver status, the objective, which
constraints are binding, the plan rounded down to whole units, and what the
model would gain from a slightly larger budget or a slightly larger limit.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit
from app.modules.data.models import Dataset, DatasetColumn, DatasetRow
from app.modules.data.service import DatasetNotFoundError, get_dataset
from app.modules.identity.access import Principal, enforce_permission
from app.modules.optimization.simplex import solve

ROLE_HINTS = {
    "sku": ("sku", "item", "product", "code"),
    "units": ("units", "quantity", "qty", "sold"),
    "revenue": ("revenue", "sales", "amount", "value"),
    "cost": ("cost", "cogs", "purchase"),
    "stock": ("stock", "on hand", "onhand", "inventory"),
    "reorder": ("reorder", "min", "reorder point", "level"),
    "date": ("date", "month", "period"),
    "region": ("region", "branch", "city", "store"),
}


class OptimisationError(ValueError):
    """The dataset cannot support this model, and the reason is explainable."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _resolve_roles(columns: list[DatasetColumn], override: dict[str, str] | None) -> dict[str, str]:
    resolved: dict[str, str] = dict(override or {})
    for column in columns:
        name = column.name.strip().lower()
        for role, hints in ROLE_HINTS.items():
            if role in resolved:
                continue
            if any(hint == name or hint in name for hint in hints):
                resolved[role] = column.name
    return resolved


def _number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def build_plan(
    session: Session,
    principal: Principal,
    dataset_id: uuid.UUID,
    *,
    budget: float,
    capacity: float,
    periods: float = 1.0,
) -> dict[str, Any]:
    """Compute the recommended purchase quantities for one dataset."""

    enforce_permission(session, principal, "optimization.run", entity_type="dataset")
    if budget <= 0:
        raise OptimisationError("invalid_budget", "The budget must be greater than zero.")
    if capacity <= 0:
        raise OptimisationError("invalid_capacity", "The storage limit must be greater than zero.")

    dataset = get_dataset(session, principal, dataset_id)
    columns = list(
        session.scalars(
            select(DatasetColumn)
            .where(DatasetColumn.dataset_id == dataset.id)
            .order_by(DatasetColumn.position)
        )
    )
    roles = _resolve_roles(columns, dataset.column_roles)
    for role in ("sku", "units", "revenue", "cost", "stock"):
        if role not in roles:
            raise OptimisationError(
                "missing_role",
                "This model needs a " + role + " column. Map one on the dataset page first.",
            )

    names = [column.name for column in columns]
    index = {name: position for position, name in enumerate(names)}
    rows = [
        list(row.values)
        for row in session.scalars(
            select(DatasetRow)
            .where(DatasetRow.dataset_id == dataset.id)
            .order_by(DatasetRow.row_number)
        )
    ]
    if not rows:
        raise OptimisationError("no_rows", "This dataset has no stored rows.")

    def cell(values: list[Any], role: str) -> Any:
        position = index.get(roles[role])
        if position is None or position >= len(values):
            return None
        return values[position]

    items: dict[str, dict[str, float]] = {}
    for values in rows:
        sku = cell(values, "sku")
        if sku is None or str(sku).strip() == "":
            continue
        key = str(sku).strip()
        record = items.setdefault(key, {"units": 0.0, "revenue": 0.0, "cost": 0.0, "stock": 0.0, "reorder": 0.0})
        record["units"] += _number(cell(values, "units")) or 0.0
        record["revenue"] += _number(cell(values, "revenue")) or 0.0
        record["cost"] += _number(cell(values, "cost")) or 0.0
        stock = _number(cell(values, "stock"))
        if stock is not None:
            record["stock"] = stock  # the last row wins: it is the current stock
        reorder = _number(cell(values, "reorder")) if "reorder" in roles else None
        if reorder is not None:
            record["reorder"] = reorder

    if not items:
        raise OptimisationError("no_items", "No item codes were found in this dataset.")

    candidates: list[dict[str, Any]] = []
    for sku, record in items.items():
        if record["units"] <= 0:
            continue
        unit_cost = record["cost"] / record["units"] if record["cost"] else 0.0
        unit_price = record["revenue"] / record["units"] if record["revenue"] else 0.0
        margin = unit_price - unit_cost
        demand = record["units"] * periods
        gap = max(0.0, demand - record["stock"])
        if gap <= 0 or margin <= 0 or unit_cost <= 0:
            continue
        candidates.append(
            {
                "sku": sku,
                "shortfall": round(gap, 4),
                "unit_cost": round(unit_cost, 4),
                "unit_price": round(unit_price, 4),
                "margin_per_unit": round(margin, 4),
                "stock": round(record["stock"], 4),
                "reorder_level": round(record["reorder"], 4),
                "demand": round(demand, 4),
            }
        )

    if not candidates:
        raise OptimisationError(
            "nothing_to_buy",
            "Every item either has enough stock or no positive margin, so there is nothing to optimise.",
        )

    candidates.sort(key=lambda item: item["sku"])
    objective = [item["margin_per_unit"] for item in candidates]
    cost_row = [item["unit_cost"] for item in candidates]
    unit_row = [1.0 for _ in candidates]
    bounds = [budget, capacity] + [item["shortfall"] for item in candidates]
    constraints = [cost_row, unit_row]
    for position, _item in enumerate(candidates):
        row = [0.0] * len(candidates)
        row[position] = 1.0
        constraints.append(row)

    result = solve(objective, constraints, bounds)

    def plan_from(values: list[float]) -> tuple[list[dict[str, Any]], float, float]:
        allocation: list[dict[str, Any]] = []
        spend = 0.0
        margin = 0.0
        for item, quantity in zip(candidates, values):
            whole = int(quantity)  # never recommend a fraction of a unit
            if whole <= 0:
                continue
            line_cost = whole * item["unit_cost"]
            line_margin = whole * item["margin_per_unit"]
            spend += line_cost
            margin += line_margin
            allocation.append(
                {
                    "sku": item["sku"],
                    "quantity": whole,
                    "unit_cost": item["unit_cost"],
                    "unit_price": item["unit_price"],
                    "cost": round(line_cost, 2),
                    "margin": round(line_margin, 2),
                    "shortfall": item["shortfall"],
                    "stock": item["stock"],
                }
            )
        return allocation, round(spend, 2), round(margin, 2)

    allocation: list[dict[str, Any]] = []
    spend = 0.0
    plan_margin = 0.0
    if result.status == "optimal":
        allocation, spend, plan_margin = plan_from(result.values)

    sensitivity: dict[str, Any] = {}
    if result.status == "optimal":
        for label, scale_budget, scale_capacity in (
            ("budget_plus_10_percent", 1.1, 1.0),
            ("capacity_plus_10_percent", 1.0, 1.1),
        ):
            retry = solve(
                objective,
                constraints,
                [budget * scale_budget, capacity * scale_capacity] + [item["shortfall"] for item in candidates],
            )
            if retry.status == "optimal":
                _alloc, _spend, retry_margin = plan_from(retry.values)
                sensitivity[label] = {
                    "margin": retry_margin,
                    "extra_margin": round(retry_margin - plan_margin, 2),
                }

    binding = []
    if result.status == "optimal":
        if 0 in result.binding:
            binding.append("budget")
        if 1 in result.binding:
            binding.append("capacity")

    payload: dict[str, Any] = {
        "dataset_id": str(dataset.id),
        "dataset_name": dataset.name,
        "source_file": dataset.source_filename,
        "model": "linear_programme: maximise margin subject to budget and storage limit",
        "status": result.status,
        "objective": round(result.objective, 2),
        "plan_margin": plan_margin,
        "plan_spend": spend,
        "budget": round(budget, 2),
        "capacity": round(capacity, 2),
        "periods": periods,
        "binding_constraints": binding,
        "allocation": allocation,
        "sensitivity": sensitivity,
        "candidates": len(candidates),
        "demand_basis": (
            "Expected demand is the total quantity sold in the file, multiplied by the periods setting "
            f"({periods:g}); the shortfall is that demand minus the last stock figure recorded for the item."
        ),
        "note": (
            "The solver returned an optimum and the plan below is that optimum rounded down to whole units. "
            "Quantities are a recommendation, not an instruction; nothing is ordered until a person approves it."
        )
        if result.status == "optimal"
        else "The solver did not reach an optimum, so no quantities are proposed.",
    }
    record_audit(
        session,
        action="optimization.run",
        entity_type="dataset",
        entity_id=dataset.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"status": result.status, "objective": payload["objective"], "items": len(allocation)},
    )
    session.commit()
    return payload
