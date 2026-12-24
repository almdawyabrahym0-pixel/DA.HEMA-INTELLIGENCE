"""Optimisation endpoint: the recommended purchase quantities for one dataset."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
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
    principal: Principal = Depends(require_permission("optimization.run")),
    session: Session = Depends(get_db),
) -> dict:
    try:
        return build_plan(
            session,
            principal,
            payload.dataset_id,
            budget=payload.budget,
            capacity=payload.capacity,
            periods=payload.periods,
        )
    except OptimisationError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": error.code, "message": error.message},
        ) from error
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
