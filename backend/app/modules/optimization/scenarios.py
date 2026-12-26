"""Scenario comparison: two sets of assumptions, the same dataset, one comparison.

A scenario stores inputs only. Both sides are recomputed at comparison time, so
a saved scenario can never show a number that has drifted from the data.

The comparison reports each side and the difference, and says which side is
better and by how much - not a single blended score, because "better" depends on
which number the reader is accountable for.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit
from app.modules.data.models import Scenario
from app.modules.data.service import get_dataset
from app.modules.identity.access import Principal, enforce_permission
from app.modules.optimization.service import OptimisationError, build_plan

REQUIRED = ("budget", "capacity")


class ScenarioNotFoundError(LookupError):
    """The scenario does not exist in the caller's organisation."""


def _check(assumptions: dict[str, Any]) -> dict[str, Any]:
    checked: dict[str, Any] = {}
    for name in REQUIRED:
        value = assumptions.get(name)
        if value is None:
            raise OptimisationError(
                "assumption_missing", f"A scenario needs a {name}."
            )
        try:
            number = float(value)
        except (TypeError, ValueError) as error:
            raise OptimisationError(
                "assumption_invalid", f"The {name} must be a number."
            ) from error
        if number <= 0:
            raise OptimisationError(
                "assumption_invalid", f"The {name} must be greater than zero."
            )
        checked[name] = number
    periods = assumptions.get("periods", 1.0)
    try:
        checked["periods"] = float(periods)
    except (TypeError, ValueError) as error:
        raise OptimisationError("assumption_invalid", "The periods must be a number.") from error
    if checked["periods"] <= 0:
        raise OptimisationError("assumption_invalid", "The periods must be greater than zero.")
    return checked


def create_scenario(
    session: Session,
    principal: Principal,
    *,
    dataset_id: uuid.UUID,
    name: str,
    assumptions: dict[str, Any],
) -> Scenario:
    enforce_permission(session, principal, "optimization.run", entity_type="scenario")
    get_dataset(session, principal, dataset_id)
    checked = _check(assumptions)
    scenario = Scenario(
        organization_id=principal.organization_id,
        dataset_id=dataset_id,
        created_by_user_id=principal.user_id,
        name=name.strip()[:200],
        assumptions=checked,
    )
    session.add(scenario)
    session.flush()
    record_audit(
        session,
        action="optimisation.scenario.created",
        entity_type="scenario",
        entity_id=scenario.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"name": scenario.name, "assumptions": checked},
    )
    session.flush()
    return scenario


def list_scenarios(session: Session, principal: Principal) -> list[Scenario]:
    return list(
        session.scalars(
            select(Scenario)
            .where(Scenario.organization_id == principal.organization_id)
            .order_by(Scenario.created_at.desc())
        )
    )


def get_scenario(session: Session, principal: Principal, scenario_id: uuid.UUID) -> Scenario:
    scenario = session.get(Scenario, scenario_id)
    if scenario is None or scenario.organization_id != principal.organization_id:
        raise ScenarioNotFoundError("scenario not found")
    return scenario


def delete_scenario(session: Session, principal: Principal, scenario_id: uuid.UUID) -> None:
    enforce_permission(session, principal, "optimization.run", entity_type="scenario")
    scenario = get_scenario(session, principal, scenario_id)
    session.delete(scenario)
    record_audit(
        session,
        action="optimisation.scenario.deleted",
        entity_type="scenario",
        entity_id=scenario_id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"name": scenario.name},
    )
    session.flush()


def _outcome(session: Session, principal: Principal, scenario: Scenario) -> dict[str, Any]:
    plan = build_plan(
        session,
        principal,
        scenario.dataset_id,
        budget=scenario.assumptions["budget"],
        capacity=scenario.assumptions["capacity"],
        periods=scenario.assumptions.get("periods", 1.0),
    )
    allocation = plan.get("allocation") or []
    return {
        "scenario_id": str(scenario.id),
        "name": scenario.name,
        "assumptions": scenario.assumptions,
        "expected_margin": plan.get("plan_margin"),
        "spend": plan.get("plan_spend"),
        "units": sum(int(line.get("quantity") or 0) for line in allocation),
        "lines": len(allocation),
        "status": plan.get("status"),
    }


def compare(
    session: Session, principal: Principal, left_id: uuid.UUID, right_id: uuid.UUID
) -> dict[str, Any]:
    left = get_scenario(session, principal, left_id)
    right = get_scenario(session, principal, right_id)
    if left.dataset_id != right.dataset_id:
        raise OptimisationError(
            "different_datasets",
            "Two scenarios can only be compared on the same dataset; otherwise the difference is not the assumptions.",
        )
    left_out = _outcome(session, principal, left)
    right_out = _outcome(session, principal, right)

    def difference(field: str) -> float | None:
        a, b = left_out.get(field), right_out.get(field)
        if a is None or b is None:
            return None
        return round(float(b) - float(a), 2)

    # The difference is right minus left, and the size of the gap is reported
    # beside it so a reader never has to work out the sign: the page names the
    # two plans and says which one is ahead, in which direction.
    left_margin, right_margin = left_out.get("expected_margin"), right_out.get("expected_margin")
    margin_gap = (
        round(abs(float(right_margin) - float(left_margin)), 2)
        if left_margin is not None and right_margin is not None
        else None
    )

    return {
        "dataset_id": str(left.dataset_id),
        "left": left_out,
        "right": right_out,
        "difference": {
            "expected_margin": difference("expected_margin"),
            "spend": difference("spend"),
            "units": difference("units"),
        },
        "difference_basis": "right minus left",
        "margin_gap": margin_gap,
        "better_margin": (
            right_out["name"]
            if (right_out.get("expected_margin") or 0) > (left_out.get("expected_margin") or 0)
            else left_out["name"]
        ),
        "note": "Both sides were recomputed now, from the data as it stands, not from a stored result.",
    }
