"""Reorder point and safety stock, with the arithmetic shown.

The two formulas this module implements are the standard ones, and they are
printed with every answer so a reader can check them instead of trusting a
number:

    safety stock  = z * sigma_demand * sqrt(lead_time)
    reorder point = mean_demand * lead_time + safety stock

``z`` is the one-sided normal quantile for the service level. It comes from a
small published table rather than a statistics library, and a service level that
is not in the table is refused instead of interpolated: a made-up z quietly
changes how much stock a business holds.

Demand is taken per period from the dataset (units sold per date), so ``sigma``
is the spread of demand between periods, not the spread of individual sales.
"""

from __future__ import annotations

import math
import uuid
from statistics import mean, pstdev
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.data.models import DatasetRow
from app.modules.data.service import DataError, columns_for, get_dataset
from app.modules.identity.access import Principal, enforce_permission
from app.modules.optimization.service import OptimisationError

SERVICE_LEVELS: dict[str, float] = {
    "0.50": 0.0,
    "0.75": 0.67,
    "0.80": 0.84,
    "0.85": 1.04,
    "0.90": 1.28,
    "0.95": 1.65,
    "0.975": 1.96,
    "0.99": 2.33,
    "0.995": 2.58,
}


def z_for(service_level: float) -> tuple[float, str]:
    """The one-sided normal quantile for a service level, and the key used."""

    key = f"{service_level:.3f}".rstrip("0").rstrip(".")
    for candidate, value in SERVICE_LEVELS.items():
        if abs(float(candidate) - service_level) < 1e-9:
            return value, candidate
    raise OptimisationError(
        "service_level_unsupported",
        "The service level must be one of: " + ", ".join(SERVICE_LEVELS) + ". "
        "It is not interpolated, because a made-up value changes how much stock is held.",
    )


def _number(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _roles(columns: list[str]) -> dict[str, str | None]:
    lowered = {name.lower(): name for name in columns}

    def pick(*candidates: str) -> str | None:
        for candidate in candidates:
            if candidate in lowered:
                return lowered[candidate]
        return None

    return {
        "date": pick("date", "day", "month", "period"),
        "item": pick("item", "sku", "product", "name"),
        "quantity": pick("units", "quantity", "qty", "sold", "demand"),
    }


def reorder_points(
    session: Session,
    principal: Principal,
    dataset_id: uuid.UUID,
    *,
    lead_time_periods: float,
    service_level: float = 0.95,
    column_overrides: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Reorder point and safety stock per item, with the inputs behind each one."""

    enforce_permission(session, principal, "data.import", entity_type="dataset")
    if lead_time_periods <= 0:
        raise OptimisationError("lead_time_invalid", "The lead time must be greater than zero.")
    z, z_key = z_for(service_level)

    dataset = get_dataset(session, principal, dataset_id)
    columns = [column.name for column in columns_for(session, dataset)]
    roles = _roles(columns)
    for role, override in (column_overrides or {}).items():
        if override not in columns:
            raise DataError("unknown_column", f"This dataset has no column called {override}.", 422)
        if role in roles:
            roles[role] = override

    missing = [role for role in ("item", "quantity") if not roles.get(role)]
    if missing:
        raise OptimisationError(
            "columns_missing",
            "This dataset has no " + " and no ".join(missing) + " column, so a reorder point cannot be computed.",
        )

    rows = [
        list(row.values)
        for row in session.scalars(
            select(DatasetRow)
            .where(DatasetRow.dataset_id == dataset.id)
            .order_by(DatasetRow.row_number)
        )
    ]

    def value_of(row: list[str], name: str | None) -> Any:
        if not name:
            return None
        index = columns.index(name)
        return row[index] if index < len(row) else ""

    # Demand per item per period: sum the quantity, then treat each period as one
    # observation. The item's own lines are kept as well, because a file with no
    # date column (or with one period per item) has no spread between periods at
    # all, and a sigma of zero would report every item as perfectly steady.
    demand: dict[str, dict[str, float]] = {}
    lines: dict[str, list[float]] = {}
    for row in rows:
        item = str(value_of(row, roles["item"])).strip()
        quantity = _number(value_of(row, roles["quantity"]))
        if not item or quantity is None:
            continue
        period = str(value_of(row, roles["date"])).strip() if roles.get("date") else "all"
        demand.setdefault(item, {})
        demand[item][period] = demand[item].get(period, 0.0) + quantity
        lines.setdefault(item, []).append(quantity)

    results = []
    line_basis = False
    for item, periods in sorted(demand.items()):
        observations = [value for value in periods.values()]
        basis = "period"
        if len(observations) < 2:
            # One period (or no date column): the spread between periods is zero
            # by construction, so the spread of this item's own lines is what
            # measures how much its demand moves.
            item_lines = lines.get(item) or observations
            if len(item_lines) > 1:
                observations = item_lines
                basis = "line"
        if not observations:
            continue
        average = mean(observations)
        sigma = pstdev(observations) if len(observations) > 1 else 0.0
        if basis == "line":
            line_basis = True
        safety = z * sigma * math.sqrt(lead_time_periods)
        point = average * lead_time_periods + safety
        results.append(
            {
                "item": item,
                "periods_observed": len(observations),
                "spread_basis": basis,
                "mean_demand": round(average, 3),
                "demand_spread": round(sigma, 3),
                "safety_stock": round(safety, 2),
                "reorder_point": round(point, 2),
            }
        )

    if not results:
        raise OptimisationError(
            "nothing_to_compute",
            "No row has both an item and a quantity, so there is nothing to compute.",
        )

    results.sort(key=lambda item: item["reorder_point"], reverse=True)
    return {
        "dataset_id": str(dataset.id),
        "dataset_name": dataset.name,
        "columns": roles,
        "lead_time_periods": lead_time_periods,
        "service_level": service_level,
        "z": z,
        "z_from_table": z_key,
        "formulas": {
            "safety_stock": "z * sigma_demand * sqrt(lead_time_periods)",
            "reorder_point": "mean_demand * lead_time_periods + safety_stock",
        },
        "items": results,
        "note": (
            (
                "This dataset has no usable period column, so sigma is the spread of each "
                "item's own lines rather than the spread between periods. "
                if line_basis
                else "Demand is measured per period from the dataset, so sigma is the spread "
                "between periods. "
            )
            + "A service level of "
            + z_key
            + " means stock is expected to cover demand in "
            + z_key
            + " of lead-time cycles, not in every one."
        ),
        "spread_basis": "line" if line_basis else "period",
    }
