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
