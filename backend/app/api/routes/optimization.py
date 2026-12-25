"""Optimisation endpoint: the recommended purchase quantities for one dataset."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.core.text import lang_from, localise_payload
from app.modules.data.service import DatasetNotFoundError
from app.modules.identity.access import Principal
from app.modules.optimization.service import OptimisationError, build_plan

router = APIRouter(prefix="/optimize", tags=["optimisation"])


class OptimiseRequest(BaseModel):
    dataset_id: uuid.UUID
    budget: float = Field(gt=0, le=1_000_000_000)
    capacity: float = Field(gt=0, le=1_000_000_000)
    periods: float = Field(default=1.0, gt=0, le=12)


@router.post("", summary="Maximise margin subject to a budget and a storage limit")
def optimise(
    payload: OptimiseRequest,
    request: Request,
    principal: Principal = Depends(require_permission("optimization.run")),
    session: Session = Depends(get_db),
) -> dict:
    try:
        return localise_payload(
            build_plan(
                session,
                principal,
                payload.dataset_id,
                budget=payload.budget,
                capacity=payload.capacity,
                periods=payload.periods,
            ),
            lang_from(request.cookies),
        )
    except OptimisationError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": error.code, "message": error.message},
        ) from error
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


class ReorderRequest(BaseModel):
    dataset_id: uuid.UUID
    lead_time_periods: float = Field(gt=0, le=365)
    service_level: float = Field(default=0.95, gt=0, lt=1)
    columns: dict[str, str] | None = None


@router.post(
    "/reorder",
    summary="Reorder point and safety stock per item, with the arithmetic shown",
)
def reorder(
    payload: ReorderRequest,
    request: Request,
    principal: Principal = Depends(require_permission("optimization.run")),
    session: Session = Depends(get_db),
) -> dict:
    from app.modules.data.service import DataError
    from app.modules.optimization.reorder import reorder_points

    try:
        return localise_payload(
            reorder_points(
                session,
                principal,
                payload.dataset_id,
                lead_time_periods=payload.lead_time_periods,
                service_level=payload.service_level,
                column_overrides=payload.columns,
            ),
            lang_from(request.cookies),
        )
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except (OptimisationError, DataError) as error:
        raise HTTPException(
            status_code=getattr(error, "status_code", 422), detail=getattr(error, "message", str(error))
        ) from error


class ScenarioCreate(BaseModel):
    dataset_id: uuid.UUID
    name: str
    assumptions: dict


@router.get("/scenarios", summary="Saved scenarios in this organisation")
def list_scenarios(
    principal: Principal = Depends(require_permission("optimization.run")),
    session: Session = Depends(get_db),
) -> dict:
    from app.modules.optimization import scenarios

    items = scenarios.list_scenarios(session, principal)
    return {
        "count": len(items),
        "scenarios": [
            {
                "id": str(item.id),
                "name": item.name,
                "dataset_id": str(item.dataset_id),
                "assumptions": item.assumptions,
            }
            for item in items
        ],
    }


@router.post("/scenarios", summary="Save a set of assumptions", status_code=status.HTTP_201_CREATED)
def create_scenario(
    payload: ScenarioCreate,
    principal: Principal = Depends(require_permission("optimization.run")),
    session: Session = Depends(get_db),
) -> dict:
    from app.modules.optimization import scenarios

    try:
        scenario = scenarios.create_scenario(
            session, principal, dataset_id=payload.dataset_id, name=payload.name, assumptions=payload.assumptions
        )
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except OptimisationError as error:
        raise HTTPException(status_code=422, detail=error.message) from error
    session.commit()
    return {
        "id": str(scenario.id),
        "name": scenario.name,
        "dataset_id": str(scenario.dataset_id),
        "assumptions": scenario.assumptions,
    }


@router.get("/scenarios/compare", summary="Two scenarios recomputed and compared")
def compare_scenarios(
    left: uuid.UUID,
    right: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_permission("optimization.run")),
    session: Session = Depends(get_db),
) -> dict:
    from app.modules.optimization import scenarios

    try:
        return localise_payload(scenarios.compare(session, principal, left, right),
                                lang_from(request.cookies))
    except scenarios.ScenarioNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except OptimisationError as error:
        raise HTTPException(status_code=422, detail=error.message) from error


@router.delete("/scenarios/{scenario_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_scenario(
    scenario_id: uuid.UUID,
    principal: Principal = Depends(require_permission("optimization.run")),
    session: Session = Depends(get_db),
) -> None:
    from app.modules.optimization import scenarios

    try:
        scenarios.delete_scenario(session, principal, scenario_id)
    except scenarios.ScenarioNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    session.commit()
