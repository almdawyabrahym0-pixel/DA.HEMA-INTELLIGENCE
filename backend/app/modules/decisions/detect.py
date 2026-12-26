"""Issue detection: propose a decision without a person starting it.

Two detectors run today, and both are explainable:

* **Stock below the reorder point.** The reorder point is computed with the same
  formula the planning page uses; an item whose stock minus expected demand is
  under that point gets a restock proposal, with the quantity that would bring
  it back to the point.
* **Duplicate rows.** A dataset whose last import recorded duplicate rows gets a
  correction proposal, measured exactly as a person's proposal would be.

Detection proposes; it never approves. A proposal that already exists in an open
state is not created again, so running detection twice does not fill the
decision list with copies of the same thing.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit
from app.modules.data.corrections import propose_correction
from app.modules.data.models import Dataset, DatasetRow, ImportIssue, ImportRun
from app.modules.data.service import DataError, columns_for, get_dataset
from app.modules.decisions import service as decisions
from app.modules.decisions.models import Decision
from app.modules.identity.access import Principal, enforce_permission
from app.modules.optimization.reorder import reorder_points
from app.modules.optimization.service import OptimisationError

OPEN_STATES = ("proposed", "approved", "in_progress")


def _already_open(session: Session, principal: Principal, kind: str, title: str) -> bool:
    existing = session.scalars(
        select(Decision)
        .where(Decision.organization_id == principal.organization_id)
        .where(Decision.kind == kind)
        .where(Decision.title == title)
        .where(Decision.status.in_(OPEN_STATES))
    ).first()
    return existing is not None


def _stock_by_item(session: Session, dataset: Dataset, columns: list[str]) -> dict[str, float]:
    """The last stock figure recorded for each item."""

    lowered = {name.lower(): name for name in columns}
    item_column = lowered.get("item") or lowered.get("sku") or lowered.get("product")
    stock_column = lowered.get("stock") or lowered.get("on_hand") or lowered.get("inventory")
    if not item_column or not stock_column:
        return {}
    rows = session.scalars(
        select(DatasetRow)
        .where(DatasetRow.dataset_id == dataset.id)
        .order_by(DatasetRow.row_number)
    )
    stock: dict[str, float] = {}
    for row in rows:
        values = list(row.values or [])
        try:
            item = str(values[columns.index(item_column)]).strip()
            raw = str(values[columns.index(stock_column)]).strip().replace(",", "")
        except (IndexError, ValueError):
            continue
        if not item or not raw:
            continue
        try:
            stock[item] = float(raw)
        except ValueError:
            continue
    return stock


def _cost_by_item(session: Session, dataset: Dataset, columns: list[str]) -> dict[str, float]:
    """The mean unit cost recorded for each item, when the file has one.

    A restock proposal is a purchase: without a cost its lines carry no money
    and the order button answers "no purchase lines" (sweep item 2).
    """

    lowered = {name.lower(): name for name in columns}
    item_column = lowered.get("item") or lowered.get("sku") or lowered.get("product")
    cost_column = (
        lowered.get("unit_cost")
        or lowered.get("cost_per_unit")
        or lowered.get("unit_price")
        or lowered.get("cost")
    )
    if not item_column or not cost_column:
        return {}
    rows = session.scalars(
        select(DatasetRow)
        .where(DatasetRow.dataset_id == dataset.id)
        .order_by(DatasetRow.row_number)
    )
    seen: dict[str, list[float]] = {}
    for row in rows:
        values = list(row.values or [])
        try:
            item = str(values[columns.index(item_column)]).strip()
            raw = str(values[columns.index(cost_column)]).strip().replace(",", "")
        except (IndexError, ValueError):
            continue
        if not item or not raw:
            continue
        try:
            seen.setdefault(item, []).append(float(raw))
        except ValueError:
            continue
    return {item: round(sum(values) / len(values), 4) for item, values in seen.items() if values}


def detect(session: Session, principal: Principal, dataset_id: uuid.UUID) -> dict[str, Any]:
    """Run the detectors and propose what they find."""

    enforce_permission(session, principal, "optimization.run", entity_type="dataset")
    dataset = get_dataset(session, principal, dataset_id)
    columns = [column.name for column in columns_for(session, dataset)]
    proposed: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []

    # 1. stock below the reorder point
    try:
        plan = reorder_points(session, principal, dataset_id, lead_time_periods=1, service_level=0.95)
    except (OptimisationError, DataError) as error:
        skipped.append({"detector": "restock", "reason": getattr(error, "message", str(error))})
        plan = None
    if plan:
        stock = _stock_by_item(session, dataset, columns)
        cost_by_item = _cost_by_item(session, dataset, columns)
        for item in plan["items"]:
            item_name = item["item"]
            on_hand = stock.get(item_name)
            if on_hand is None:
                continue
            expected_demand = item["mean_demand"]
            projected = on_hand - expected_demand
            if projected >= item["reorder_point"]:
                continue
            quantity = max(0.0, round(item["reorder_point"] - projected, 2))
            if quantity <= 0:
                continue
            title = f"Restock {item_name}"
            if _already_open(session, principal, "restock", title):
                skipped.append({"detector": "restock", "reason": title + " is already open"})
                continue
            decision = decisions.propose(
                session,
                principal,
                kind="restock",
                title=title,
                summary=(
                    f"{item_name}: {on_hand:g} in stock, expected demand {expected_demand:g}, reorder point "
                    f"{item['reorder_point']:g}. Ordering {quantity:g} would bring it back to the point. "
                    "This was proposed by issue detection, not by a person."
                ),
                payload={
                    "detected_by": "stock_below_reorder_point",
                    "item": item_name,
                    "on_hand": on_hand,
                    "expected_demand": expected_demand,
                    "reorder_point": item["reorder_point"],
                    "quantity": quantity,
                    "unit_cost": cost_by_item.get(item_name),
                    # The line the order copies. A proposal with no cost has no
                    # money in it, so it carries no line and the order says so.
                    "allocation": (
                        [
                            {
                                "sku": item_name,
                                "quantity": quantity,
                                "unit_cost": cost_by_item[item_name],
                            }
                        ]
                        if item_name in cost_by_item
                        else []
                    ),
                },
                dataset_id=dataset.id,
            )
            proposed.append({"kind": "restock", "title": title, "decision_id": str(decision.id)})

    # 2. duplicate rows recorded by the last import
    last_run = session.scalars(
        select(ImportRun).where(ImportRun.dataset_id == dataset.id).order_by(ImportRun.created_at.desc())
    ).first()
    duplicates = 0
    if last_run is not None:
        duplicates = len(
            session.scalars(
                select(ImportIssue)
                .where(ImportIssue.import_run_id == last_run.id)
                .where(ImportIssue.issue_type == "duplicate_row")
            ).all()
        )
    if duplicates:
        title = "Remove duplicate rows"
        if _already_open(session, principal, "data_correction", title):
            skipped.append({"detector": "duplicates", "reason": title + " is already open"})
        else:
            try:
                decision = propose_correction(
                    session, principal, dataset_id, correction="drop_duplicate_rows"
                )
                proposed.append(
                    {"kind": "data_correction", "title": title, "decision_id": str(decision.id)}
                )
            except DataError as error:
                skipped.append({"detector": "duplicates", "reason": error.message})

    record_audit(
        session,
        action="decision.detected",
        entity_type="dataset",
        entity_id=dataset.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"proposed": len(proposed), "skipped": len(skipped)},
    )
    session.flush()

    return {
        "dataset_id": str(dataset.id),
        "dataset_name": dataset.name,
        "proposed": proposed,
        "skipped": skipped,
        "note": (
            "Detection proposes; it never approves. A proposal already open for the same item is "
            "not created again, so running this twice does not duplicate the list."
        ),
    }
