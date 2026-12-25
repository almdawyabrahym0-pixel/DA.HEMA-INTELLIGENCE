"""Corrections to an imported dataset, proposed and approved like any decision.

A correction is not applied because a program decided to: it is proposed with
the exact effect it would have, it lands in the decisions module with its
evidence, and a named person approves it. The approval is what changes the
data, and the change is audited.

The three corrections here are the ones that can be stated and measured
exactly. Nothing imputes a value: replacing a missing number with a guess would
be a decision the product has no right to make on its own.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit
from app.modules.data.models import Dataset, DatasetRow
from app.modules.data.service import DataError, get_dataset
from app.modules.decisions import service as decisions
from app.modules.identity.access import Principal, enforce_permission

CORRECTIONS: dict[str, str] = {
    "drop_duplicate_rows": "Remove rows that repeat an earlier row exactly.",
    "drop_rows_missing": "Remove rows where the named column is empty.",
    "trim_whitespace": "Trim leading and trailing spaces in every cell.",
}


def _rows(session: Session, dataset: Dataset) -> list[DatasetRow]:
    return list(
        session.scalars(
            select(DatasetRow)
            .where(DatasetRow.dataset_id == dataset.id)
            .order_by(DatasetRow.row_number)
        )
    )


def _effect(
    rows: list[DatasetRow], correction: str, column: str | None, columns: list[str]
) -> dict[str, Any]:
    """What the correction would change, computed on the stored rows."""

    if correction == "drop_duplicate_rows":
        seen: set[tuple[str, ...]] = set()
        kept = 0
        removed = 0
        for row in rows:
            key = tuple(row.values or [])
            if key in seen:
                removed += 1
            else:
                seen.add(key)
                kept += 1
        return {"rows_before": len(rows), "rows_after": kept, "rows_removed": removed, "cells_changed": 0}

    if correction == "drop_rows_missing":
        if not column:
            raise DataError("column_required", "Say which column a row must fill to be kept.", 422)
        if column not in columns:
            raise DataError("unknown_column", f"This dataset has no column called {column}.", 422)
        index = columns.index(column)
        kept = 0
        for row in rows:
            values = row.values or []
            if index < len(values) and str(values[index]).strip():
                kept += 1
        return {
            "rows_before": len(rows),
            "rows_after": kept,
            "rows_removed": len(rows) - kept,
            "cells_changed": 0,
        }

    if correction == "trim_whitespace":
        changed = 0
        for row in rows:
            for value in row.values or []:
                if isinstance(value, str) and value != value.strip():
                    changed += 1
        return {
            "rows_before": len(rows),
            "rows_after": len(rows),
            "rows_removed": 0,
            "cells_changed": changed,
        }

    raise DataError(
        "unknown_correction",
        "A correction must be one of: " + ", ".join(sorted(CORRECTIONS)) + ".",
        422,
    )


def propose_correction(
    session: Session,
    principal: Principal,
    dataset_id: uuid.UUID,
    *,
    correction: str,
    column: str | None = None,
) -> Any:
    """Measure the effect and put it in front of a person as a decision."""

    enforce_permission(session, principal, "data.import", entity_type="dataset")
    dataset = get_dataset(session, principal, dataset_id)
    rows = _rows(session, dataset)
    columns = [item.name for item in dataset.columns]
    effect = _effect(rows, correction, column, columns)

    if effect["rows_removed"] == 0 and effect["cells_changed"] == 0:
        raise DataError(
            "nothing_to_correct",
            "This correction would change nothing in the dataset, so there is nothing to approve.",
            422,
        )

    payload = {
        "correction": correction,
        "description": CORRECTIONS[correction],
        "column": column,
        "dataset_id": str(dataset.id),
        "dataset_name": dataset.name,
        **effect,
    }
    title = CORRECTIONS[correction].rstrip(".")
    def _count(value: int, singular: str, plural: str) -> str:
        return f"{value} {singular if value == 1 else plural}"

    summary = (
        f"{dataset.name}: {title.lower()}. "
        f"{_count(effect['rows_removed'], 'row', 'rows')} would be removed and "
        f"{_count(effect['cells_changed'], 'cell', 'cells')} changed, "
        f"leaving {effect['rows_after']} of {effect['rows_before']} rows. "
        "Nothing changes until this is approved."
    )
    return decisions.propose(
        session,
        principal,
        kind="data_correction",
        title=title[:200],
        summary=summary,
        payload=payload,
        dataset_id=dataset.id,
    )


def apply_approved(session: Session, principal: Principal, decision: Any) -> dict[str, Any]:
    """Apply an approved correction to the dataset it names.

    Called from the approval path, after the decision has been recorded, so an
    approved correction that could not be applied leaves the decision approved
    and the failure visible rather than silently undone.
    """

    payload = decision.payload or {}
    correction = payload.get("correction")
    dataset_id = payload.get("dataset_id")
    if not dataset_id:
        raise DataError("no_dataset", "This correction does not name a dataset.", 422)

    dataset = get_dataset(session, principal, uuid.UUID(str(dataset_id)))
    rows = _rows(session, dataset)
    columns = [item.name for item in dataset.columns]
    removed = 0
    changed = 0

    if correction == "drop_duplicate_rows":
        seen: set[tuple[str, ...]] = set()
        for row in rows:
            key = tuple(row.values or [])
            if key in seen:
                session.delete(row)
                removed += 1
            else:
                seen.add(key)
    elif correction == "drop_rows_missing":
        column = payload.get("column")
        if column not in columns:
            raise DataError("unknown_column", f"This dataset has no column called {column}.", 422)
        index = columns.index(column)
        for row in rows:
            values = row.values or []
            if index >= len(values) or not str(values[index]).strip():
                session.delete(row)
                removed += 1
    elif correction == "trim_whitespace":
        for row in rows:
            values = list(row.values or [])
            new_values = [value.strip() if isinstance(value, str) else value for value in values]
            if new_values != values:
                row.values = new_values
                changed += sum(1 for a, b in zip(values, new_values) if a != b)
    else:
        raise DataError("unknown_correction", "This correction is not one this build can apply.", 422)

    dataset.row_count = max(0, dataset.row_count - removed)
    record_audit(
        session,
        action="data.correction.applied",
        entity_type="dataset",
        entity_id=dataset.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={
            "correction": correction,
            "decision_id": str(decision.id),
            "rows_removed": removed,
            "cells_changed": changed,
        },
    )
    session.flush()
    return {"rows_removed": removed, "cells_changed": changed, "rows_after": dataset.row_count}
