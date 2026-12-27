"""The query builder: group a dataset's rows, aggregate a column, keep the query.

Every result carries the query that produced it and the number of rows it read,
so a number on the screen can be checked against the data instead of trusted.

Two rules:

* Only the columns that exist in the dataset can be used. A name that is not a
  column is refused, not silently ignored.
* An aggregation over no rows reports nothing (``None``), never zero. A zero
  would read as a measured value.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit
from app.modules.data.exclusions import counted_rows
from app.modules.data.models import Dataset, DatasetRow, SavedQuery
from app.modules.data.service import DataError, columns_for, get_dataset
from app.modules.identity.access import Principal, enforce_permission

AGGREGATIONS = ("sum", "count", "average", "min", "max")
FILTER_OPERATORS = ("equals", "not_equals", "greater_than", "less_than", "contains", "is_empty")
MAX_GROUPS = 200


class QueryNotFoundError(LookupError):
    """The saved query does not exist in the caller's organisation."""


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


def _matches(value: Any, operator: str, expected: Any) -> bool:
    text = "" if value is None else str(value)
    if operator == "is_empty":
        return not text.strip()
    if operator == "contains":
        return str(expected).lower() in text.lower()
    if operator in ("greater_than", "less_than"):
        left = _number(text)
        right = _number(expected)
        if left is None or right is None:
            return False
        return left > right if operator == "greater_than" else left < right
    if operator == "equals":
        return text.strip() == str(expected).strip()
    if operator == "not_equals":
        return text.strip() != str(expected).strip()
    raise DataError(
        "unknown_filter", "A filter must be one of: " + ", ".join(FILTER_OPERATORS) + ".", 422
    )


def validate_spec(spec: dict[str, Any], columns: list[str]) -> dict[str, Any]:
    """Check a query against the dataset's columns before it runs."""

    group_by = spec.get("group_by")
    group_by_2 = spec.get("group_by_2")
    metric = spec.get("metric")
    aggregation = spec.get("aggregation", "sum")
    filters = spec.get("filters") or []
    limit = int(spec.get("limit") or 50)

    if group_by and group_by not in columns:
        raise DataError("unknown_column", f"This dataset has no column called {group_by}.", 422)
    if group_by_2 and group_by_2 not in columns:
        raise DataError("unknown_column", f"This dataset has no column called {group_by_2}.", 422)
    if aggregation not in AGGREGATIONS:
        raise DataError(
            "unknown_aggregation",
            "The aggregation must be one of: " + ", ".join(AGGREGATIONS) + ".",
            422,
        )
    if aggregation != "count" and not metric:
        raise DataError("metric_required", f"{aggregation} needs a column to work on.", 422)
    if metric and metric not in columns:
        raise DataError("unknown_column", f"This dataset has no column called {metric}.", 422)
    if not isinstance(filters, list):
        raise DataError("bad_filters", "Filters must be a list.", 422)
    for item in filters:
        if not isinstance(item, dict):
            raise DataError("bad_filters", "Each filter must be an object.", 422)
        if item.get("column") not in columns:
            raise DataError(
                "unknown_column", f"This dataset has no column called {item.get('column')}.", 422
            )
        if item.get("operator", "equals") not in FILTER_OPERATORS:
            raise DataError(
                "unknown_filter",
                "A filter must be one of: " + ", ".join(FILTER_OPERATORS) + ".",
                422,
            )
    return {
        "group_by": group_by or None,
        "group_by_2": group_by_2 or None,
        "metric": metric or None,
        "aggregation": aggregation,
        "filters": [
            {
                "column": item["column"],
                "operator": item.get("operator", "equals"),
                "value": item.get("value"),
            }
            for item in filters
        ],
        "limit": max(1, min(limit, MAX_GROUPS)),
    }


def run_query(
    session: Session,
    principal: Principal,
    dataset_id: uuid.UUID,
    spec: dict[str, Any],
) -> dict[str, Any]:
    """Group the stored rows and aggregate one column."""

    dataset = get_dataset(session, principal, dataset_id)
    columns = [column.name for column in columns_for(session, dataset)]
    checked = validate_spec(spec, columns)

    stored = [
        list(row.values)
        for row in session.scalars(
            select(DatasetRow)
            .where(DatasetRow.dataset_id == dataset.id)
            .order_by(DatasetRow.row_number)
        )
    ]
    # The file's totals row and its exact duplicates are not rows to group.
    rows, _excluded = counted_rows(stored, columns_for(session, dataset))

    def value_of(row: list[str], name: str) -> Any:
        index = columns.index(name)
        return row[index] if index < len(row) else ""

    kept = 0
    groups: dict[str, list[float]] = {}
    counts: dict[str, int] = {}
    matrix: dict[tuple[str, str], list[float]] = {}
    matrix_counts: dict[tuple[str, str], int] = {}
    for row in rows:
        if not all(
            _matches(value_of(row, item["column"]), item["operator"], item["value"])
            for item in checked["filters"]
        ):
            continue
        kept += 1
        key = str(value_of(row, checked["group_by"])).strip() if checked["group_by"] else "All rows"
        counts[key] = counts.get(key, 0) + 1
        if checked["group_by_2"]:
            column_key = str(value_of(row, checked["group_by_2"])).strip()
            cell = (key, column_key)
            matrix_counts[cell] = matrix_counts.get(cell, 0) + 1
        number = _number(value_of(row, checked["metric"])) if checked["metric"] else None
        if number is not None:
            groups.setdefault(key, []).append(number)
            if checked["group_by_2"]:
                matrix.setdefault(cell, []).append(number)

    results = []
    for key, count in counts.items():
        values = groups.get(key, [])
        if checked["aggregation"] == "count":
            value: float | None = float(count)
        elif not values:
            value = None
        elif checked["aggregation"] == "sum":
            value = round(sum(values), 4)
        elif checked["aggregation"] == "average":
            value = round(sum(values) / len(values), 4)
        elif checked["aggregation"] == "min":
            value = min(values)
        else:
            value = max(values)
        results.append(
            {
                "group": key,
                "value": value,
                "rows": count,
                "numbers_used": len(values) if checked["metric"] else count,
            }
        )

    results.sort(key=lambda item: (item["value"] is None, -(item["value"] or 0)))
    results = results[: checked["limit"]]

    heatmap = None
    if checked["group_by_2"]:
        row_keys = [item["group"] for item in results]
        column_keys: list[str] = []
        for (_row, column) in matrix_counts:
            if column not in column_keys:
                column_keys.append(column)
        column_keys.sort()

        def _cell(row_key: str, column_key: str) -> float | None:
            values = matrix.get((row_key, column_key), [])
            count = matrix_counts.get((row_key, column_key), 0)
            if checked["aggregation"] == "count":
                return float(count)
            if not values:
                return None
            if checked["aggregation"] == "sum":
                return round(sum(values), 4)
            if checked["aggregation"] == "average":
                return round(sum(values) / len(values), 4)
            if checked["aggregation"] == "min":
                return min(values)
            return max(values)

        heatmap = {
            "rows": row_keys,
            "columns": column_keys,
            "cells": [[_cell(row_key, column_key) for column_key in column_keys] for row_key in row_keys],
        }

    return {
        "heatmap": heatmap,
        "dataset_id": str(dataset.id),
        "dataset_name": dataset.name,
        "query": checked,
        "rows_read": len(rows),
        "rows_matched": kept,
        "groups": len(counts),
        "results": results,
    }


def save_query(
    session: Session,
    principal: Principal,
    dataset_id: uuid.UUID,
    *,
    name: str,
    spec: dict[str, Any],
) -> SavedQuery:
    enforce_permission(session, principal, "data.import", entity_type="saved_query")
    dataset = get_dataset(session, principal, dataset_id)
    columns = [column.name for column in columns_for(session, dataset)]
    checked = validate_spec(spec, columns)
    saved = SavedQuery(
        organization_id=principal.organization_id,
        dataset_id=dataset.id,
        created_by_user_id=principal.user_id,
        name=name.strip()[:200],
        spec=checked,
    )
    session.add(saved)
    session.flush()
    record_audit(
        session,
        action="analytics.query.saved",
        entity_type="saved_query",
        entity_id=saved.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"name": saved.name, "dataset_id": str(dataset.id), "spec": checked},
    )
    session.flush()
    return saved


def list_queries(session: Session, principal: Principal) -> list[SavedQuery]:
    return list(
        session.scalars(
            select(SavedQuery)
            .where(SavedQuery.organization_id == principal.organization_id)
            .order_by(SavedQuery.created_at.desc())
        )
    )


def get_query(session: Session, principal: Principal, query_id: uuid.UUID) -> SavedQuery:
    saved = session.get(SavedQuery, query_id)
    if saved is None or saved.organization_id != principal.organization_id:
        raise QueryNotFoundError("query not found")
    return saved


def delete_query(session: Session, principal: Principal, query_id: uuid.UUID) -> None:
    enforce_permission(session, principal, "data.import", entity_type="saved_query")
    saved = get_query(session, principal, query_id)
    session.delete(saved)
    record_audit(
        session,
        action="analytics.query.deleted",
        entity_type="saved_query",
        entity_id=query_id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"name": saved.name},
    )
    session.flush()


def scatter(
    session: Session,
    principal: Principal,
    dataset_id: uuid.UUID,
    *,
    x_column: str,
    y_column: str,
    limit: int = 500,
) -> dict[str, Any]:
    """Two numeric columns as points, one per row.

    A row missing either number is skipped and counted, not drawn at zero: a
    point at zero would be a claim the data does not make.
    """

    dataset = get_dataset(session, principal, dataset_id)
    columns = [column.name for column in columns_for(session, dataset)]
    for name in (x_column, y_column):
        if name not in columns:
            raise DataError("unknown_column", f"This dataset has no column called {name}.", 422)
    limit = max(1, min(int(limit), 2000))

    stored = [
        list(row.values)
        for row in session.scalars(
            select(DatasetRow)
            .where(DatasetRow.dataset_id == dataset.id)
            .order_by(DatasetRow.row_number)
        )
    ]
    rows, _excluded = counted_rows(stored, columns_for(session, dataset))

    def value_of(row: list[str], name: str) -> Any:
        index = columns.index(name)
        return row[index] if index < len(row) else ""

    points = []
    skipped = 0
    for row in rows:
        x = _number(value_of(row, x_column))
        y = _number(value_of(row, y_column))
        if x is None or y is None:
            skipped += 1
            continue
        points.append({"x": x, "y": y})

    sampled = points[:limit]
    return {
        "dataset_id": str(dataset.id),
        "dataset_name": dataset.name,
        "x_column": x_column,
        "y_column": y_column,
        "points": sampled,
        "points_total": len(points),
        "points_drawn": len(sampled),
        "skipped_rows": skipped,
        "rows_read": len(rows),
    }
