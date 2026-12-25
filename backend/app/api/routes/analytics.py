"""The query builder: run a grouped aggregation and keep the query."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.modules.analytics import query as queries
from app.modules.data.service import DataError, DatasetNotFoundError
from app.modules.identity.access import Principal

router = APIRouter(prefix="/analytics", tags=["analytics"])


class QuerySpec(BaseModel):
    group_by: str | None = None
    group_by_2: str | None = None
    metric: str | None = None
    aggregation: str = "sum"
    filters: list[dict[str, Any]] = Field(default_factory=list)
    limit: int = 50


class RunQuery(BaseModel):
    dataset_id: uuid.UUID
    spec: QuerySpec


class SaveQueryRequest(BaseModel):
    dataset_id: uuid.UUID
    name: str
    spec: QuerySpec


class SavedQueryBody(BaseModel):
    id: str
    name: str
    dataset_id: str
    spec: dict[str, Any]
    created_at: str | None


class SavedQueryList(BaseModel):
    count: int
    queries: list[SavedQueryBody]


def _saved_body(item) -> SavedQueryBody:
    return SavedQueryBody(
        id=str(item.id),
        name=item.name,
        dataset_id=str(item.dataset_id),
        spec=item.spec,
        created_at=item.created_at.isoformat() if item.created_at else None,
    )


@router.post("/query", summary="Run a grouped aggregation over a dataset")
def run_query(
    payload: RunQuery,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return queries.run_query(session, principal, payload.dataset_id, payload.spec.model_dump())
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error


@router.get("/queries", summary="Saved queries in this organisation", response_model=SavedQueryList)
def list_queries(
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> SavedQueryList:
    items = queries.list_queries(session, principal)
    return SavedQueryList(count=len(items), queries=[_saved_body(item) for item in items])


@router.post(
    "/queries",
    summary="Save a query; its columns are checked against the dataset now",
    response_model=SavedQueryBody,
    status_code=status.HTTP_201_CREATED,
)
def save_query(
    payload: SaveQueryRequest,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> SavedQueryBody:
    try:
        saved = queries.save_query(
            session,
            principal,
            payload.dataset_id,
            name=payload.name,
            spec=payload.spec.model_dump(),
        )
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    session.commit()
    return _saved_body(saved)


@router.post("/queries/{query_id}/run", summary="Run a saved query")
def run_saved_query(
    query_id: uuid.UUID,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        saved = queries.get_query(session, principal, query_id)
    except queries.QueryNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    try:
        result = queries.run_query(session, principal, saved.dataset_id, saved.spec)
    except DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    result["saved_query"] = {"id": str(saved.id), "name": saved.name}
    return result


@router.delete("/queries/{query_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_query(
    query_id: uuid.UUID,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> None:
    try:
        queries.delete_query(session, principal, query_id)
    except queries.QueryNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    session.commit()


class ScatterRequest(BaseModel):
    dataset_id: uuid.UUID
    x_column: str
    y_column: str
    limit: int = 500


@router.post("/scatter", summary="Two numeric columns as points, one per row")
def scatter(
    payload: ScatterRequest,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return queries.scatter(
            session,
            principal,
            payload.dataset_id,
            x_column=payload.x_column,
            y_column=payload.y_column,
            limit=payload.limit,
        )
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error


# ---------------------------------------------------------------- KPIs

from app.modules.analytics import kpi as kpis  # noqa: E402


class KpiCreate(BaseModel):
    dataset_id: uuid.UUID
    name: str
    spec: QuerySpec
    target: float
    direction: str = "higher_is_better"
    warning_at: float | None = None
    critical_at: float | None = None
    owner_name: str | None = None
    department: str | None = None
    unit: str | None = None


class KpiUpdate(BaseModel):
    name: str | None = None
    spec: QuerySpec | None = None
    target: float | None = None
    direction: str | None = None
    warning_at: float | None = None
    critical_at: float | None = None
    owner_name: str | None = None
    department: str | None = None
    unit: str | None = None
    is_active: bool | None = None
    note: str | None = None


class KpiBody(BaseModel):
    id: str
    name: str
    dataset_id: str
    spec: dict[str, Any]
    target: float | None
    direction: str
    warning_at: float | None
    critical_at: float | None
    owner_name: str | None
    department: str | None
    unit: str | None
    version: int
    is_active: bool


class KpiVersionBody(BaseModel):
    version: int
    snapshot: dict[str, Any]
    note: str | None
    changed_at: str | None


def _kpi_body(item) -> KpiBody:
    return KpiBody(
        id=str(item.id),
        name=item.name,
        dataset_id=str(item.dataset_id),
        spec=item.spec,
        target=item.target,
        direction=item.direction,
        warning_at=item.warning_at,
        critical_at=item.critical_at,
        owner_name=item.owner_name,
        department=item.department,
        unit=item.unit,
        version=item.current_version,
        is_active=item.is_active,
    )


@router.get("/kpis", summary="KPIs with their measured value and status")
def list_kpis(
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    items = kpis.list_kpis(session, principal)
    return {
        "count": len(items),
        "kpis": [kpis.evaluate(session, principal, item) for item in items],
    }


@router.post("/kpis", summary="Define a KPI with a target, an owner and its levels", status_code=status.HTTP_201_CREATED)
def create_kpi(
    payload: KpiCreate,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> KpiBody:
    try:
        kpi = kpis.create_kpi(
            session,
            principal,
            dataset_id=payload.dataset_id,
            name=payload.name,
            spec=payload.spec.model_dump(),
            target=payload.target,
            direction=payload.direction,
            warning_at=payload.warning_at,
            critical_at=payload.critical_at,
            owner_name=payload.owner_name,
            department=payload.department,
            unit=payload.unit,
        )
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    session.commit()
    return _kpi_body(kpi)


@router.get("/kpis/{kpi_id}/versions", summary="Every recorded version of a KPI", response_model=list[KpiVersionBody])
def kpi_versions(
    kpi_id: uuid.UUID,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> list[KpiVersionBody]:
    try:
        items = kpis.versions(session, principal, kpi_id)
    except kpis.KpiNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return [
        KpiVersionBody(
            version=item.version,
            snapshot=item.snapshot,
            note=item.note,
            changed_at=item.created_at.isoformat() if item.created_at else None,
        )
        for item in items
    ]


@router.patch("/kpis/{kpi_id}", summary="Change a KPI, recording a new version", response_model=KpiBody)
def update_kpi(
    kpi_id: uuid.UUID,
    payload: KpiUpdate,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> KpiBody:
    changes = {key: value for key, value in payload.model_dump().items() if value is not None}
    note = changes.pop("note", None)
    if "spec" in changes:
        changes["spec"] = dict(changes["spec"])
    try:
        kpi = kpis.update_kpi(session, principal, kpi_id, note=note, **changes)
    except kpis.KpiNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    session.commit()
    return _kpi_body(kpi)


@router.delete("/kpis/{kpi_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_kpi(
    kpi_id: uuid.UUID,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> None:
    try:
        kpis.delete_kpi(session, principal, kpi_id)
    except kpis.KpiNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    session.commit()


@router.get("/forecasts", summary="The model registry: every fit recorded, newest first")
def forecast_registry(
    dataset_id: uuid.UUID | None = None,
    limit: int = 100,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    from sqlalchemy import select

    from app.modules.data.models import ForecastFit

    statement = (
        select(ForecastFit)
        .where(ForecastFit.organization_id == principal.organization_id)
        .order_by(ForecastFit.created_at.desc())
        .limit(max(1, min(int(limit), 500)))
    )
    if dataset_id is not None:
        statement = statement.where(ForecastFit.dataset_id == dataset_id)
    items = list(session.scalars(statement))
    return {
        "count": len(items),
        "fits": [
            {
                "id": str(item.id),
                "dataset_id": str(item.dataset_id),
                "model": item.model,
                "parameters": item.parameters,
                "mae": item.mae,
                "mape": item.mape,
                "holdout": item.holdout,
                "periods": item.periods,
                "chosen": item.chosen,
                "fitted_at": item.created_at.isoformat() if item.created_at else None,
            }
            for item in items
        ],
    }
