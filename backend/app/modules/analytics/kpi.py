"""User-defined KPIs: what it measures, its target, its owner, and its history.

A KPI is a saved query plus a judgement: a target, a direction, and the levels
at which someone should worry. The value is always computed from the rows, and
the status is computed from the value and the target — never stored as a label
someone typed.

Every change writes an immutable snapshot, so "what did this KPI mean in
March" has an answer.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.analytics import query as queries
from app.modules.audit.service import record_audit
from app.modules.data.models import KpiDefinition, KpiVersion
from app.modules.data.service import DataError, columns_for, get_dataset
from app.modules.identity.access import Principal, enforce_permission

DIRECTIONS = ("higher_is_better", "lower_is_better")


class KpiNotFoundError(LookupError):
    """The KPI does not exist in the caller's organisation."""


def _snapshot(kpi: KpiDefinition) -> dict[str, Any]:
    return {
        "name": kpi.name,
        "dataset_id": str(kpi.dataset_id),
        "spec": kpi.spec,
        "target": kpi.target,
        "direction": kpi.direction,
        "warning_at": kpi.warning_at,
        "critical_at": kpi.critical_at,
        "owner_name": kpi.owner_name,
        "department": kpi.department,
        "unit": kpi.unit,
        "is_active": kpi.is_active,
        "version": kpi.current_version,
    }


def _write_version(
    session: Session, principal: Principal, kpi: KpiDefinition, note: str | None = None
) -> None:
    session.add(
        KpiVersion(
            kpi_id=kpi.id,
            version=kpi.current_version,
            snapshot=_snapshot(kpi),
            changed_by_user_id=principal.user_id,
            note=(note or "")[:2000] or None,
        )
    )
    session.flush()


def _check(
    direction: str,
    target: float | None,
    warning_at: float | None,
    critical_at: float | None,
) -> None:
    if direction not in DIRECTIONS:
        raise DataError(
            "unknown_direction",
            "A KPI direction must be higher_is_better or lower_is_better.",
            422,
        )
    if target is None:
        raise DataError("target_required", "A KPI needs a target, or it cannot be judged.", 422)
    if warning_at is None and critical_at is None:
        return
    if warning_at is None or critical_at is None:
        raise DataError(
            "thresholds_incomplete",
            "Give both a warning level and a critical level, or neither.",
            422,
        )
    if direction == "higher_is_better" and not (critical_at < warning_at <= target):
        raise DataError(
            "thresholds_out_of_order",
            "For a higher-is-better KPI the critical level must be below the warning level, "
            "and both at or below the target.",
            422,
        )
    if direction == "lower_is_better" and not (target <= warning_at < critical_at):
        raise DataError(
            "thresholds_out_of_order",
            "For a lower-is-better KPI the warning level must be at or above the target, "
            "and the critical level above the warning level.",
            422,
        )


def create_kpi(
    session: Session,
    principal: Principal,
    *,
    dataset_id: uuid.UUID,
    name: str,
    spec: dict[str, Any],
    target: float,
    direction: str = "higher_is_better",
    warning_at: float | None = None,
    critical_at: float | None = None,
    owner_name: str | None = None,
    department: str | None = None,
    unit: str | None = None,
) -> KpiDefinition:
    enforce_permission(session, principal, "data.import", entity_type="kpi")
    dataset = get_dataset(session, principal, dataset_id)
    columns = [column.name for column in columns_for(session, dataset)]
    checked = queries.validate_spec(spec, columns)
    _check(direction, target, warning_at, critical_at)

    kpi = KpiDefinition(
        organization_id=principal.organization_id,
        dataset_id=dataset.id,
        created_by_user_id=principal.user_id,
        name=name.strip()[:200],
        unit=(unit or "").strip()[:20] or None,
        spec=checked,
        target=target,
        direction=direction,
        warning_at=warning_at,
        critical_at=critical_at,
        owner_name=(owner_name or "").strip()[:120] or None,
        department=(department or "").strip()[:120] or None,
        current_version=1,
        is_active=True,
    )
    session.add(kpi)
    session.flush()
    _write_version(session, principal, kpi, note="Created")
    record_audit(
        session,
        action="analytics.kpi.created",
        entity_type="kpi",
        entity_id=kpi.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"name": kpi.name, "target": kpi.target, "version": kpi.current_version},
    )
    session.flush()
    return kpi


def update_kpi(
    session: Session,
    principal: Principal,
    kpi_id: uuid.UUID,
    *,
    note: str | None = None,
    **changes: Any,
) -> KpiDefinition:
    """Change a KPI, writing a new immutable version."""

    enforce_permission(session, principal, "data.import", entity_type="kpi")
    kpi = get_kpi(session, principal, kpi_id)

    if "spec" in changes and changes["spec"] is not None:
        dataset = get_dataset(session, principal, kpi.dataset_id)
        columns = [column.name for column in columns_for(session, dataset)]
        changes["spec"] = queries.validate_spec(changes["spec"], columns)

    allowed = {
        "name",
        "spec",
        "target",
        "direction",
        "warning_at",
        "critical_at",
        "owner_name",
        "department",
        "unit",
        "is_active",
    }
    for field, value in changes.items():
        if field in allowed and value is not None:
            setattr(kpi, field, value.strip()[:200] if isinstance(value, str) and field == "name" else value)

    _check(kpi.direction, kpi.target, kpi.warning_at, kpi.critical_at)
    kpi.current_version += 1
    _write_version(session, principal, kpi, note=note or "Updated")
    record_audit(
        session,
        action="analytics.kpi.updated",
        entity_type="kpi",
        entity_id=kpi.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"name": kpi.name, "version": kpi.current_version},
    )
    session.flush()
    return kpi


def list_kpis(session: Session, principal: Principal) -> list[KpiDefinition]:
    return list(
        session.scalars(
            select(KpiDefinition)
            .where(KpiDefinition.organization_id == principal.organization_id)
            .order_by(KpiDefinition.created_at.desc())
        )
    )


def get_kpi(session: Session, principal: Principal, kpi_id: uuid.UUID) -> KpiDefinition:
    kpi = session.get(KpiDefinition, kpi_id)
    if kpi is None or kpi.organization_id != principal.organization_id:
        raise KpiNotFoundError("kpi not found")
    return kpi


def versions(session: Session, principal: Principal, kpi_id: uuid.UUID) -> list[KpiVersion]:
    kpi = get_kpi(session, principal, kpi_id)
    return list(
        session.scalars(
            select(KpiVersion)
            .where(KpiVersion.kpi_id == kpi.id)
            .order_by(KpiVersion.version.desc())
        )
    )


def delete_kpi(session: Session, principal: Principal, kpi_id: uuid.UUID) -> None:
    enforce_permission(session, principal, "data.import", entity_type="kpi")
    kpi = get_kpi(session, principal, kpi_id)
    session.delete(kpi)
    record_audit(
        session,
        action="analytics.kpi.deleted",
        entity_type="kpi",
        entity_id=kpi_id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"name": kpi.name},
    )
    session.flush()


def status_for(kpi: KpiDefinition, value: float | None) -> str:
    """Judge a measured value against the KPI's target and levels.

    The status is computed, never stored: a value with no measurement is
    ``no_data``, and nothing else is inferred from a missing number.
    """

    if value is None:
        return "no_data"
    if kpi.direction == "higher_is_better":
        if kpi.target is not None and value >= kpi.target:
            return "on_target"
        if kpi.critical_at is not None and value < kpi.critical_at:
            return "critical"
        if kpi.warning_at is not None and value < kpi.warning_at:
            return "warning"
        return "below_target"
    if kpi.target is not None and value <= kpi.target:
        return "on_target"
    if kpi.critical_at is not None and value > kpi.critical_at:
        return "critical"
    if kpi.warning_at is not None and value > kpi.warning_at:
        return "warning"
    return "above_target"


def evaluate(session: Session, principal: Principal, kpi: KpiDefinition) -> dict[str, Any]:
    """Run the KPI's query and judge the result.

    A KPI measures one number, so a grouped query is evaluated as its total:
    the grouping is dropped and the same aggregate runs over every row the
    filters keep. Reading the first group's value made a KPI on "quantity by
    product" report 964 (one product) instead of 4,414, and judged it critical
    on that number - the alert raised from it inherited the same wrong value.
    """

    spec = dict(kpi.spec)
    if spec.get("group_by") or spec.get("group_by_2"):
        spec = {**spec, "group_by": None, "group_by_2": None}
    result = queries.run_query(session, principal, kpi.dataset_id, spec)
    value = result["results"][0]["value"] if result["results"] else None
    return {
        "kpi_id": str(kpi.id),
        "name": kpi.name,
        "value": value,
        "target": kpi.target,
        "direction": kpi.direction,
        "status": status_for(kpi, value),
        "unit": kpi.unit,
        "owner_name": kpi.owner_name,
        "department": kpi.department,
        "version": kpi.current_version,
        "rows_read": result["rows_read"],
        "rows_matched": result["rows_matched"],
    }
