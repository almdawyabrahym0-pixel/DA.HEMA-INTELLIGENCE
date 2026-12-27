"""Data management endpoints: upload a file, read its profile, read the dashboard.

Every endpoint requires a bearer token and the ``data.import`` permission, and
every query is scoped to the caller's organisation in the service layer.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.pagination import InvalidCursorError, decode_cursor, next_cursor
from app.api.deps import get_db, require_permission
from app.core.text import content_disposition, lang_from, localise_error, localise_payload
from app.modules.data import service, sources
from app.modules.data.models import Dataset
from app.modules.data.service import DataError, DatasetNotFoundError
from app.modules.identity.access import Principal

_forecast_log = logging.getLogger("dahema.forecast")

router = APIRouter(prefix="/data", tags=["data"])

def max_upload_bytes() -> int:
    """The largest file the import accepts, from DAHEMA_MAX_UPLOAD_MB.

    The byte ceiling is not the only one: the profiler refuses a file with more
    than 200,000 rows and the database keeps the first 50,000 of them, so a
    limit far above this one would only move the refusal later.
    """

    from app.core.config import get_settings

    return max(1, int(get_settings().max_upload_mb)) * 1024 * 1024


class ColumnBody(BaseModel):
    position: int
    name: str
    detected_type: str
    type_source: str = "detected"
    null_count: int
    distinct_count: int
    sample_values: list[str] | None = None


class IssueBody(BaseModel):
    row_number: int | None
    column_name: str | None
    issue_type: str
    code: str | None = None
    params: dict | None = None
    message: str


class DatasetSummary(BaseModel):
    id: str
    name: str
    source_filename: str
    sheet_name: str | None
    rows: int
    columns: int
    byte_size: int
    status: str
    quality_score: float
    missing_cells: int
    duplicate_rows: int
    created_at: str | None


class DatasetDetail(DatasetSummary):
    column_profiles: list[ColumnBody]
    issues: list[IssueBody]
    stored_rows: int
    # Which column plays which business role, so the dataset page can show the
    # mapping it saved instead of an empty grid (BUG-QA-021).
    column_roles: dict[str, str] = {}
    # The roles the engine will use, mapping plus name detection, so the
    # dropdowns show what is really in force (launch check, item 3).
    detected_roles: dict[str, str] = {}


class DatasetListResponse(BaseModel):
    count: int
    datasets: list[DatasetSummary]


class TrendPoint(BaseModel):
    period: str
    rows: int
    measure: float | None


class TopValue(BaseModel):
    value: str
    count: int


class DashboardResponse(BaseModel):
    dataset_id: str
    name: str
    rows: int
    columns: int
    stored_rows: int
    numeric_totals: dict[str, float]
    excluded: dict[str, Any] | None = None
    measure_column: str | None
    date_column: str | None
    top_values: dict[str, list[TopValue]]
    trend: list[TrendPoint]


def _summary(session: Session, dataset, run) -> DatasetSummary:
    report = (run.report if run else None) or {}
    return DatasetSummary(
        id=str(dataset.id),
        name=dataset.name,
        source_filename=dataset.source_filename,
        sheet_name=dataset.sheet_name,
        # The rows a reader can count, counted from the rows that are stored
        # now: a cleaning run rewrites them, and the newest import report can
        # still describe the file as it arrived (27 Dec 2026).
        rows=service.countable_rows(session, dataset),
        columns=dataset.column_count,
        byte_size=dataset.byte_size,
        status=dataset.status,
        quality_score=float(run.quality_score) if run else 0.0,
        missing_cells=int(report.get("missing_cells", 0)),
        duplicate_rows=int(report.get("duplicate_rows", 0)),
        created_at=dataset.created_at.isoformat() if dataset.created_at else None,
    )


def _detail(session: Session, dataset, run) -> DatasetDetail:
    summary = _summary(session, dataset, run)
    report = (run.report if run else None) or {}
    columns = [
        ColumnBody(
            position=column.position,
            name=column.name,
            detected_type=column.detected_type,
            type_source=column.type_source,
            null_count=column.null_count,
            distinct_count=column.distinct_count,
            sample_values=column.sample_values,
        )
        for column in service.columns_for(session, dataset)
    ]
    issues = [
        IssueBody(
            row_number=issue.row_number,
            column_name=issue.column_name,
            issue_type=issue.issue_type,
            code=issue.code,
            params=issue.params,
            message=issue.message,
        )
        for issue in service.issues_for_run(session, run)
    ]
    return DatasetDetail(
        **summary.model_dump(),
        column_profiles=columns,
        issues=issues,
        stored_rows=int(report.get("stored_rows", 0)),
        column_roles=dict(dataset.column_roles or {}),
        detected_roles=_detected_roles(columns, dataset.column_roles or {}),
    )


def _detected_roles(columns, override: dict) -> dict[str, str]:
    """The roles the engine will actually use: the mapping the person set, and
    for every role they left alone, the column the name hints pick.

    The page used to show "not mapped" for every dropdown while the dashboard
    was already reading those columns, which read as "the system did not
    understand my file" (launch check, item 3).
    """
    from app.modules.optimization.service import _resolve_roles

    return _resolve_roles(columns, override or None)


class DatasetBundle(BaseModel):
    count: int
    datasets: list["DatasetDetail"]


@router.post(
    "/datasets",
    status_code=status.HTTP_201_CREATED,
    summary="Upload a CSV or XLSX file, profile it and keep the import record",
    response_model=DatasetDetail | DatasetBundle,
)
def upload_dataset(
    response: Response,
    file: UploadFile = File(..., description="A .csv, .xlsx or .json file. Formulas are never executed."),
    name: str | None = Form(default=None, description="Optional display name for the dataset"),
    sheet: str | None = Form(default=None, description="Worksheet name for an XLSX file"),
    all_sheets: bool = Form(default=False, description="Import every worksheet as its own dataset"),
    client_ref: str | None = Form(
        default=None,
        description=(
            "A reference the page keeps for one chosen file. Sending it again returns the "
            "dataset the first attempt already created instead of importing the rows twice."
        ),
    ),
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> DatasetDetail | DatasetBundle:
    filename = (file.filename or "upload.csv").strip()
    content = file.file.read(max_upload_bytes() + 1)
    if len(content) > max_upload_bytes():
        raise HTTPException(
            status_code=413,
            detail=f"The file is larger than the {max_upload_bytes() // (1024 * 1024)} MB limit.",
        )
    # A retry after an answer that never arrived carries the same reference as
    # the first attempt. The file is already stored, so it is returned instead
    # of imported a second time: a visitor who reloaded the page, or whose
    # connection dropped while a redeploy was running, used to end up with two
    # copies of the same rows (first-60-seconds review, 27 Dec 2026).
    if client_ref and not all_sheets:
        digest = hashlib.sha256(content).hexdigest()
        existing = service.find_recent_upload(session, principal, content_hash=digest)
        if existing is not None:
            response.status_code = status.HTTP_200_OK
            return _detail(session, existing, service.latest_run(session, existing))
    try:
        if all_sheets:
            datasets = service.store_upload_all_sheets(
                session, principal, filename=filename, content=content, name=name
            )
            session.commit()
            return DatasetBundle(
                count=len(datasets),
                datasets=[
                    _detail(session, item, service.latest_run(session, item)) for item in datasets
                ],
            )
        dataset = service.store_upload(
            session,
            principal,
            filename=filename,
            content=content,
            name=name,
            sheet_name=sheet or None,
        )
    except DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error

    session.commit()
    run = service.latest_run(session, dataset)
    return _detail(session, dataset, run)


class FillRequest(BaseModel):
    column: str
    strategy: str = "constant"
    value: str | None = None


class CleanRequest(BaseModel):
    drop_duplicates: bool = False
    drop_incomplete: bool = False
    fill: FillRequest | None = None


@router.post(
    "/datasets/{dataset_id}/clean",
    summary="Apply a cleaning rule to a dataset and re-profile it",
    response_model=DatasetDetail,
)
def clean_dataset(
    dataset_id: uuid.UUID,
    payload: CleanRequest,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> DatasetDetail:
    try:
        dataset = service.clean_dataset(
            session,
            principal,
            dataset_id,
            drop_duplicates=payload.drop_duplicates,
            drop_incomplete=payload.drop_incomplete,
            fill=payload.fill.model_dump() if payload.fill else None,
        )
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    session.commit()
    return _detail(session, dataset, service.latest_run(session, dataset))


class ColumnRequest(BaseModel):
    action: str
    position: int
    name: str | None = None
    column_type: str | None = None


@router.post(
    "/datasets/{dataset_id}/columns",
    summary="Rename, drop or retype one column",
    response_model=DatasetDetail,
)
def column_operation(
    dataset_id: uuid.UUID,
    payload: ColumnRequest,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> DatasetDetail:
    try:
        dataset = service.column_operation(
            session,
            principal,
            dataset_id,
            action=payload.action,
            position=payload.position,
            name=payload.name,
            column_type=payload.column_type,
        )
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    session.commit()
    return _detail(session, dataset, service.latest_run(session, dataset))


@router.get(
    "/datasets",
    summary="Datasets in the caller's organisation, newest first",
    response_model=DatasetListResponse,
)
def list_datasets(
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> DatasetListResponse:
    datasets = service.list_datasets(session, principal, limit=limit)
    return DatasetListResponse(
        count=len(datasets),
        datasets=[_summary(session, dataset, service.latest_run(session, dataset)) for dataset in datasets],
    )


@router.post(
    "/datasets/{dataset_id}/reimport",
    summary="Import a new file over an existing dataset, keeping its history",
    response_model=DatasetDetail,
    status_code=status.HTTP_201_CREATED,
)
def reimport_dataset(
    dataset_id: uuid.UUID,
    file: UploadFile = File(..., description="The new .csv, .xlsx or .json file for this dataset."),
    sheet: str | None = Form(default=None, description="Worksheet name for an XLSX file"),
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> DatasetDetail:
    filename = (file.filename or "upload.csv").strip()
    content = file.file.read(max_upload_bytes() + 1)
    if len(content) > max_upload_bytes():
        raise HTTPException(
            status_code=413,
            detail=f"The file is larger than the {max_upload_bytes() // (1024 * 1024)} MB limit.",
        )
    try:
        dataset = service.store_reimport(
            session,
            principal,
            dataset_id,
            filename=filename,
            content=content,
            sheet_name=sheet or None,
        )
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except service.DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    session.commit()
    session.refresh(dataset)
    return _detail(session, dataset, service.latest_run(session, dataset))


class SyncCreate(BaseModel):
    source_id: str
    table: str | None = None
    query: str | None = None
    interval_minutes: int = 1440
    max_rows: int = 20_000
    name: str | None = None


class SyncBody(BaseModel):
    id: str
    source_id: str
    dataset_id: str
    dataset_name: str | None
    table_name: str | None
    query: str | None
    interval_minutes: int
    enabled: bool
    last_run_at: str | None
    next_run_at: str
    last_status: str | None
    last_message: str | None


class SyncListResponse(BaseModel):
    count: int
    schedules: list[SyncBody]


@router.get("/sync", summary="Scheduled reads of a source into a dataset", response_model=SyncListResponse)
def list_sync(
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> SyncListResponse:
    from app.modules.data import sync

    items = sync.list_schedules(session, principal)
    names = {}
    for item in items:
        dataset = session.get(Dataset, item.dataset_id)
        names[item.dataset_id] = dataset.name if dataset else None
    return SyncListResponse(
        count=len(items),
        schedules=[
            SyncBody(
                id=str(item.id),
                source_id=str(item.source_id),
                dataset_id=str(item.dataset_id),
                dataset_name=names.get(item.dataset_id),
                table_name=item.table_name,
                query=item.query,
                interval_minutes=item.interval_minutes,
                enabled=item.enabled,
                last_run_at=item.last_run_at.isoformat() if item.last_run_at else None,
                next_run_at=item.next_run_at.isoformat(),
                last_status=item.last_status,
                last_message=item.last_message,
            )
            for item in items
        ],
    )


@router.post(
    "/sync",
    summary="Read once now and repeat on a clock into the dataset that read creates",
    response_model=SyncBody,
    status_code=status.HTTP_201_CREATED,
)
def create_sync(
    body: SyncCreate,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> SyncBody:
    from app.modules.data import sync, sources

    try:
        schedule = sync.create_schedule(
            session,
            principal,
            source_id=uuid.UUID(body.source_id),
            table=body.table,
            query=body.query,
            interval_minutes=body.interval_minutes,
            max_rows=body.max_rows,
            name=body.name,
        )
    except sources.SourceNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except service.DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    session.commit()
    dataset = session.get(Dataset, schedule.dataset_id)
    return SyncBody(
        id=str(schedule.id),
        source_id=str(schedule.source_id),
        dataset_id=str(schedule.dataset_id),
        dataset_name=dataset.name if dataset else None,
        table_name=schedule.table_name,
        query=schedule.query,
        interval_minutes=schedule.interval_minutes,
        enabled=schedule.enabled,
        last_run_at=schedule.last_run_at.isoformat() if schedule.last_run_at else None,
        next_run_at=schedule.next_run_at.isoformat(),
        last_status=schedule.last_status,
        last_message=schedule.last_message,
    )


@router.delete("/sync/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_sync(
    schedule_id: uuid.UUID,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> None:
    from app.modules.data import sync

    try:
        sync.delete_schedule(session, principal, schedule_id)
    except sync.ScheduleNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    session.commit()


@router.post("/sync/{schedule_id}/run", summary="Run one schedule now")
def run_sync_now(
    schedule_id: uuid.UUID,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> dict:
    from app.modules.data import sync

    try:
        result = sync.run_now(session, principal, schedule_id)
    except sync.ScheduleNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    session.commit()
    return result


class CorrectionBody(BaseModel):
    correction: str
    column: str | None = None


@router.post(
    "/datasets/{dataset_id}/corrections",
    summary="Propose a correction; it is applied only when a person approves it",
    status_code=status.HTTP_201_CREATED,
)
def propose_correction(
    dataset_id: uuid.UUID,
    body: CorrectionBody,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> dict:
    from app.modules.data import corrections

    try:
        decision = corrections.propose_correction(
            session, principal, dataset_id, correction=body.correction, column=body.column
        )
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except service.DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return {
        "decision_id": str(decision.id),
        "title": decision.title,
        "summary": decision.summary,
        "status": decision.status,
        "payload": decision.payload,
    }


class SourceBody(BaseModel):
    id: str
    name: str
    kind: str
    host: str | None
    port: int | None
    database: str
    username: str | None
    last_test_at: str | None
    last_test_ok: bool | None
    last_test_message: str | None


class SourceListResponse(BaseModel):
    count: int
    sources: list[SourceBody]


class SourceCreate(BaseModel):
    name: str
    kind: str
    database: str
    host: str | None = None
    port: int | None = None
    username: str | None = None
    password: str | None = None


class SourceTestResult(BaseModel):
    ok: bool
    message: str
    tested_at: str


class SourcePull(BaseModel):
    table: str | None = None
    query: str | None = None
    max_rows: int = 20_000
    name: str | None = None


def _source_body(source) -> SourceBody:
    return SourceBody(
        id=str(source.id),
        name=source.name,
        kind=source.kind,
        host=source.host,
        port=source.port,
        database=source.database,
        username=source.username,
        last_test_at=source.last_test_at.isoformat() if source.last_test_at else None,
        last_test_ok=source.last_test_ok,
        last_test_message=source.last_test_message,
    )


@router.get("/sources", summary="Database sources this organisation reads from", response_model=SourceListResponse)
def list_sources(
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> SourceListResponse:
    items = sources.list_sources(session, principal)
    return SourceListResponse(count=len(items), sources=[_source_body(item) for item in items])


@router.post(
    "/sources",
    summary="Register a database source; the password is stored encrypted and never returned",
    response_model=SourceBody,
    status_code=status.HTTP_201_CREATED,
)
def create_source(
    body: SourceCreate,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> SourceBody:
    try:
        source = sources.create_source(
            session,
            principal,
            name=body.name,
            kind=body.kind,
            database=body.database,
            host=body.host,
            port=body.port,
            username=body.username,
            password=body.password,
        )
    except service.DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    session.commit()
    return _source_body(source)


@router.delete("/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(
    source_id: uuid.UUID,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> None:
    try:
        sources.delete_source(session, principal, source_id)
    except sources.SourceNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    session.commit()


@router.post("/sources/{source_id}/test", summary="Open a connection and record the result", response_model=SourceTestResult)
def test_source(
    source_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> SourceTestResult:
    try:
        result = sources.test_source(session, principal, source_id)
    except sources.SourceNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except service.DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    session.commit()
    # The sentence is written on the server, so it follows the page's language,
    # and it is stored: the row kept saying "failed" with no reason (final
    # review, item 3).
    result["message"] = localise_error(result.get("message"), lang_from(request.cookies))
    source = sources.get_source(session, principal, source_id)
    source.last_test_message = result["message"]
    session.commit()
    return SourceTestResult(**result)


@router.post(
    "/sources/{source_id}/pull",
    summary="Read rows from a source into a new dataset",
    response_model=DatasetDetail,
    status_code=status.HTTP_201_CREATED,
)
def pull_source(
    source_id: uuid.UUID,
    body: SourcePull,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> DatasetDetail:
    try:
        dataset = sources.pull_source(
            session,
            principal,
            source_id,
            table=body.table,
            query=body.query,
            max_rows=body.max_rows,
            name=body.name,
        )
    except sources.SourceNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except service.DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    session.commit()
    return _detail(session, dataset, service.latest_run(session, dataset))


class QualityCategory(BaseModel):
    type: str
    count: int


class QualityRun(BaseModel):
    at: str
    score: float
    accepted: int
    rejected: int


class QualityDataset(BaseModel):
    dataset_id: str
    name: str
    rows: int
    columns: int
    latest_score: float | None
    previous_score: float | None
    latest_run_at: str | None
    rows_accepted: int | None
    rows_rejected: int | None
    history: list[QualityRun]
    issue_categories: list[QualityCategory]


class QualityOverview(BaseModel):
    count: int
    datasets: list[QualityDataset]


@router.get(
    "/quality",
    summary="Quality history and issue categories for every dataset",
    response_model=QualityOverview,
)
def quality_overview(
    request: Request,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> QualityOverview:
    return QualityOverview(
        **localise_payload(service.quality_overview(session, principal), lang_from(request.cookies))
    )


@router.get(
    "/datasets/{dataset_id}",
    summary="One dataset with its column profile and its issue list",
    response_model=DatasetDetail,
)
def get_dataset(
    dataset_id: uuid.UUID,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> DatasetDetail:
    try:
        dataset = service.get_dataset(session, principal, dataset_id)
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return _detail(session, dataset, service.latest_run(session, dataset))


class RunBody(BaseModel):
    id: str
    status: str
    rows_total: int
    rows_accepted: int
    rows_rejected: int
    quality_score: float
    created_at: str | None
    note: str | None = None


class RunListResponse(BaseModel):
    count: int
    runs: list[RunBody]
    next_cursor: str | None = None


class SheetListResponse(BaseModel):
    filename: str
    sheets: list[str]


class MappingRequest(BaseModel):
    mapping: dict[str, str] = {}


class ViewRequest(BaseModel):
    name: str
    dataset_id: uuid.UUID
    start: str | None = None
    end: str | None = None
    compare: str = "previous"


class ViewBody(BaseModel):
    id: str
    name: str
    dataset_id: str
    start: str | None
    end: str | None
    compare: str
    created_at: str | None


class ViewListResponse(BaseModel):
    count: int
    views: list[ViewBody]


class RowBody(BaseModel):
    row_number: int
    values: list[str | None]
    excluded: str | None = None


class RowsResponse(BaseModel):
    dataset_id: str
    columns: list[str]
    total: int
    offset: int
    limit: int
    excluded: dict[str, Any] | None = None
    rows: list[RowBody]


class HistoryPoint(BaseModel):
    period: str
    value: float


class ModelScore(BaseModel):
    name: str
    mae: float
    mape: float | None


class ForecastPoint(BaseModel):
    period: str
    value: float
    low: float
    high: float


class ForecastResponse(BaseModel):
    dataset_id: str
    dataset_name: str
    source_file: str
    measure: str
    history: list[HistoryPoint]
    models: list[ModelScore]
    chosen: str | None
    forecast: list[ForecastPoint]
    periods: int
    holdout: int
    note: str | None = None


class KpiBody(BaseModel):
    code: str
    name: str
    definition: str
    formula: str
    value: float | None
    unit: str
    columns_used: list[str]
    available: bool
    previous_value: float | None = None
    change_percent: float | None = None
    # A sentence when the figure looks like a reading mistake rather than a
    # result (a 99.9% margin means the cost was summed, not multiplied).
    warning: str | None = None
    # Which column is missing, so the card can name the real gap.
    reason: str | None = None


class SeriesPoint(BaseModel):
    period: str
    value: float
    rows: int


class PeriodBody(BaseModel):
    start: str | None
    end: str | None


class AnalyticsResponse(BaseModel):
    dataset_id: str
    dataset_name: str
    source_file: str
    period: PeriodBody
    kpis: list[KpiBody]
    series: list[SeriesPoint]
    excluded: dict[str, Any] | None = None
    comparison: PeriodBody | None = None


@router.post(
    "/datasets/{dataset_id}/mapping",
    summary="Map the dataset's columns onto business roles",
    response_model=DatasetDetail,
)
def set_mapping(
    dataset_id: uuid.UUID,
    payload: MappingRequest,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> DatasetDetail:
    try:
        dataset = service.set_mapping(session, principal, dataset_id, payload.mapping)
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    session.commit()
    return _detail(session, dataset, service.latest_run(session, dataset))


@router.post(
    "/views",
    status_code=status.HTTP_201_CREATED,
    summary="Save a named dataset and period",
    response_model=ViewBody,
)
def create_view(
    payload: ViewRequest,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> ViewBody:
    try:
        view = service.create_view(
            session,
            principal,
            name=payload.name,
            dataset_id=payload.dataset_id,
            start=payload.start,
            end=payload.end,
            compare=payload.compare,
        )
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    session.commit()
    return _view_body(view)


@router.get("/views", summary="Saved views for the caller's organisation", response_model=ViewListResponse)
def list_views(
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> ViewListResponse:
    views = service.list_views(session, principal)
    return ViewListResponse(count=len(views), views=[_view_body(view) for view in views])


@router.delete(
    "/views/{view_id}",
    summary="Delete a saved view",
    response_model=dict,
)
def delete_view(
    view_id: uuid.UUID,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> dict:
    try:
        service.delete_view(session, principal, view_id)
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    session.commit()
    return {"deleted": True}


def _view_body(view) -> ViewBody:
    return ViewBody(
        id=str(view.id),
        name=view.name,
        dataset_id=str(view.dataset_id),
        start=view.period_start,
        end=view.period_end,
        compare=view.compare,
        created_at=view.created_at.isoformat() if view.created_at else None,
    )


def _finite(value):
    """Replace NaN and infinities anywhere in a payload with None.

    JSON has no NaN, and Python's encoder refuses it, so a single non-finite
    number in a model's parameters turned a working page into a 500.
    """
    import math

    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _finite(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(item) for item in value]
    return value


@router.get(
    "/datasets/{dataset_id}/forecast",
    summary="Monthly forecast with every model scored on a holdout window",
    response_model=ForecastResponse,
)
def dataset_forecast(
    dataset_id: uuid.UUID,
    request: Request,
    periods: int = Query(default=3, ge=1, le=24),
    holdout: int = Query(default=3, ge=1, le=12),
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> ForecastResponse:
    try:
        payload = service.forecast(
            session, principal, dataset_id, periods=periods, holdout=holdout
        )
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except Exception as error:  # noqa: BLE001 - a page must not answer with a bare 500
        # The forecast is the one screen a visitor may have seen working in the
        # walkthrough, so a crash here is worse than an honest refusal. Everything
        # needed to diagnose it is written to the log, and the person gets a
        # sentence instead of a server error.
        _forecast_log.exception(
            "forecast failed: dataset=%s org=%s periods=%s holdout=%s",
            dataset_id,
            principal.organization_id,
            periods,
            holdout,
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "The forecast could not be computed for this dataset. The problem has "
                "been recorded with its details; try a different dataset, or the same "
                "one with fewer forecast periods."
            ),
        ) from error
    # The response model is validated here, inside the guard, and non-finite
    # numbers are cleared first: a NaN or an infinity in a fitted parameter made
    # the JSON encoder raise after the handler had returned, so the page showed
    # "Unexpected server error" with nothing in the log to say why.
    try:
        clean = _finite(localise_payload(payload, lang_from(request.cookies)))
        return ForecastResponse(**clean)
    except Exception as error:  # noqa: BLE001 - never answer a page with a bare 500
        _forecast_log.exception(
            "forecast response could not be built: dataset=%s org=%s periods=%s holdout=%s",
            dataset_id,
            principal.organization_id,
            periods,
            holdout,
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "The forecast could not be computed for this dataset. The problem has "
                "been recorded with its details; try a different dataset, or the same "
                "one with fewer forecast periods."
            ),
        ) from error


@router.get(
    "/datasets/{dataset_id}/rows",
    summary="The rows behind a KPI, paginated and period filtered",
    response_model=RowsResponse,
)
def dataset_rows(
    dataset_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    start: str | None = Query(default=None),
    end: str | None = Query(default=None),
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> RowsResponse:
    from datetime import date as _date

    def parse(value: str | None) -> "date | None":
        if not value:
            return None
        try:
            return _date.fromisoformat(value)
        except ValueError as error:
            raise HTTPException(
                status_code=422, detail="Dates must be in YYYY-MM-DD format."
            ) from error

    try:
        payload = service.rows_page(
            session,
            principal,
            dataset_id,
            limit=limit,
            offset=offset,
            start=parse(start),
            end=parse(end),
        )
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return RowsResponse(**payload)


@router.get(
    "/datasets/{dataset_id}/analytics",
    summary="KPIs with their definition, formula and columns, plus a period comparison",
    response_model=AnalyticsResponse,
)
def dataset_analytics(
    dataset_id: uuid.UUID,
    request: Request,
    start: str | None = Query(default=None, description="Period start, YYYY-MM-DD"),
    end: str | None = Query(default=None, description="Period end, YYYY-MM-DD"),
    compare: str = Query(default="previous", pattern="^(previous|none)$"),
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> AnalyticsResponse:
    from datetime import date as _date

    def parse(value: str | None, label: str):
        if not value:
            return None
        try:
            return _date.fromisoformat(value)
        except ValueError as error:
            raise HTTPException(
                status_code=422, detail=f"{label} must be a date in YYYY-MM-DD format."
            ) from error

    try:
        # The page sends its language in the cookie, so the sentences the
        # server writes come back in the same language the page is showing.
        lang = "ar" if (request.cookies.get("dahema_lang") or "").lower().startswith("ar") else "en"
        payload = service.analytics(
            session,
            principal,
            dataset_id,
            start=parse(start, "start"),
            end=parse(end, "end"),
            compare=compare,
            lang=lang,
        )
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except DataError as error:
        raise HTTPException(
            status_code=error.status_code, detail={"code": error.code, "message": error.message}
        ) from error
    return AnalyticsResponse(**payload)


@router.get(
    "/datasets/{dataset_id}/runs",
    summary="Every import and cleaning run for a dataset, newest first",
    response_model=RunListResponse,
)
def dataset_runs(
    dataset_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None, description="next_cursor from the previous page"),
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> RunListResponse:
    try:
        position = decode_cursor(cursor) if cursor else None
    except InvalidCursorError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    try:
        runs = service.runs_for(session, principal, dataset_id, limit=limit, cursor=position)
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return RunListResponse(
        count=len(runs),
        next_cursor=next_cursor(runs, limit),
        runs=[
            RunBody(
                id=str(run.id),
                status=run.status,
                rows_total=run.rows_total,
                rows_accepted=run.rows_accepted,
                rows_rejected=run.rows_rejected,
                quality_score=float(run.quality_score),
                created_at=run.created_at.isoformat() if run.created_at else None,
                note=(run.report or {}).get("note"),
            )
            for run in runs
        ],
    )


@router.post(
    "/sheets",
    summary="List the worksheets of an XLSX file before importing it",
    response_model=SheetListResponse,
)
def list_workbook_sheets(
    file: UploadFile = File(..., description="An .xlsx file"),
    principal: Principal = Depends(require_permission("data.import")),
) -> SheetListResponse:
    filename = (file.filename or "upload.xlsx").strip()
    content = file.file.read(max_upload_bytes() + 1)
    if len(content) > max_upload_bytes():
        raise HTTPException(
            status_code=413,
            detail=f"The file is larger than the {max_upload_bytes() // (1024 * 1024)} MB limit.",
        )
    try:
        sheets = service.sheets_for(filename, content)
    except DataError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return SheetListResponse(filename=filename, sheets=sheets)


@router.get(
    "/datasets/{dataset_id}/impact",
    summary="What deleting this dataset would remove, counted now",
)
def dataset_delete_impact(
    dataset_id: uuid.UUID,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> dict:
    try:
        return service.dataset_impact(session, principal, dataset_id)
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.delete(
    "/datasets/{dataset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a dataset, its rows and everything computed from them",
)
def delete_dataset(
    dataset_id: uuid.UUID,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> Response:
    try:
        service.delete_dataset(session, principal, dataset_id)
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/datasets/{dataset_id}/dashboard",
    summary="KPIs and series computed from the imported rows",
    response_model=DashboardResponse,
)
def dataset_dashboard(
    dataset_id: uuid.UUID,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> DashboardResponse:
    try:
        payload = service.dashboard(session, principal, dataset_id)
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return DashboardResponse(**payload)


@router.get(
    "/datasets/{dataset_id}/export/rows.csv",
    summary="Download the cleaned rows as CSV",
    response_class=Response,
)
def export_rows_csv(
    dataset_id: uuid.UUID,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> Response:
    try:
        filename, content = service.export_rows(session, principal, dataset_id)
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": content_disposition(filename)},
    )


@router.get(
    "/datasets/{dataset_id}/export/kpis.csv",
    summary="Download the KPI table as CSV, with definitions and formulas",
    response_class=Response,
)
def export_kpis_csv(
    dataset_id: uuid.UUID,
    start: str | None = Query(default=None),
    end: str | None = Query(default=None),
    compare: str = Query(default="previous", pattern="^(previous|none)$"),
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> Response:
    from datetime import date as _date

    def parse(value: str | None) -> "date | None":
        if not value:
            return None
        try:
            return _date.fromisoformat(value)
        except ValueError as error:
            raise HTTPException(
                status_code=422, detail="Dates must be in YYYY-MM-DD format."
            ) from error

    try:
        filename, content = service.export_kpis(
            session,
            principal,
            dataset_id,
            start=parse(start),
            end=parse(end),
            compare=compare,
        )
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": content_disposition(filename)},
    )
