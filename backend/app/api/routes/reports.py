"""Reports: generate a frozen set of figures, list them, download them."""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.pagination import InvalidCursorError, decode_cursor, next_cursor
from app.api.deps import get_db, require_permission
from app.modules.data.service import DataError, DatasetNotFoundError
from app.modules.identity.access import Principal
from app.modules.reports import service
from app.modules.reports.service import ReportNotFoundError
from app.core.text import content_disposition, lang_from

router = APIRouter(prefix="/reports", tags=["reports"])


class GenerateRequest(BaseModel):
    dataset_id: uuid.UUID
    name: str = Field(min_length=1, max_length=160)
    start: str | None = None
    end: str | None = None
    # Which parts of the report to write. Omit for all of them: the KPIs, the
    # forecast and the quality summary. The header is always written.
    sections: list[str] | None = Field(
        default=None,
        description="Any of: kpis, forecast, quality. Omit for all three.",
        examples=[["kpis"]],
    )


class ReportBody(BaseModel):
    id: str
    name: str
    dataset_id: str
    dataset_name: str
    source_file: str | None
    period_start: str | None
    period_end: str | None
    created_at: str
    kpi_count: int
    sections: list[str] = []


class ReportListResponse(BaseModel):
    count: int
    reports: list[ReportBody]
    next_cursor: str | None = None


def _body(report) -> ReportBody:
    return ReportBody(
        id=str(report.id),
        name=report.name,
        dataset_id=str(report.dataset_id),
        dataset_name=report.payload.get("dataset_name", ""),
        source_file=report.payload.get("source_file"),
        period_start=report.period_start,
        period_end=report.period_end,
        created_at=report.created_at.isoformat(),
        kpi_count=len(report.payload.get("kpis") or []),
        sections=report.payload.get("sections") or [],
    )


def _parse(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise HTTPException(
            status_code=422, detail="Dates must be in YYYY-MM-DD format."
        ) from error


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Generate a report and keep its figures",
    response_model=ReportBody,
)
def generate_report(
    payload: GenerateRequest,
    request: Request,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> ReportBody:
    try:
        report = service.generate(
            session,
            principal,
            payload.dataset_id,
            name=payload.name,
            start=_parse(payload.start),
            end=_parse(payload.end),
            lang=lang_from(request.cookies),
            sections=payload.sections,
        )
    except service.ReportError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)
        ) from error
    except DatasetNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except DataError as error:
        raise HTTPException(
            status_code=error.status_code, detail={"code": error.code, "message": error.message}
        ) from error
    return _body(report)


@router.get("", summary="Reports in the caller's organisation", response_model=ReportListResponse)
def list_reports(
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None, description="next_cursor from the previous page"),
    principal: Principal = Depends(require_permission("analytics.read")),
    session: Session = Depends(get_db),
) -> ReportListResponse:
    try:
        position = decode_cursor(cursor) if cursor else None
    except InvalidCursorError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    reports = service.list_reports(session, principal, limit=limit, cursor=position)
    return ReportListResponse(
        count=len(reports),
        reports=[_body(report) for report in reports],
        next_cursor=next_cursor(reports, limit),
    )


@router.get("/{report_id}", summary="One report, with its frozen figures", response_model=ReportBody)
def get_report(
    report_id: uuid.UUID,
    principal: Principal = Depends(require_permission("analytics.read")),
    session: Session = Depends(get_db),
) -> ReportBody:
    try:
        return _body(service.get_report(session, principal, report_id))
    except ReportNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.delete(
    "/{report_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a report"
)
def delete_report(
    report_id: uuid.UUID,
    principal: Principal = Depends(require_permission("data.import")),
    session: Session = Depends(get_db),
) -> Response:
    try:
        service.delete_report(session, principal, report_id)
    except ReportNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{report_id}/download.csv", summary="Download a report as CSV", response_class=Response)
def download_csv(
    report_id: uuid.UUID,
    principal: Principal = Depends(require_permission("analytics.read")),
    session: Session = Depends(get_db),
) -> Response:
    try:
        filename, content = service.to_csv(session, principal, report_id)
    except ReportNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": content_disposition(filename)},
    )


@router.get("/{report_id}/download.xlsx", summary="Download a report as Excel", response_class=Response)
def download_xlsx(
    report_id: uuid.UUID,
    principal: Principal = Depends(require_permission("analytics.read")),
    session: Session = Depends(get_db),
) -> Response:
    try:
        filename, content = service.to_xlsx(session, principal, report_id)
    except ReportNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": content_disposition(filename)},
    )


@router.get("/{report_id}/download.pdf", summary="Download a report as PDF", response_class=Response)
def download_pdf(
    report_id: uuid.UUID,
    principal: Principal = Depends(require_permission("analytics.read")),
    session: Session = Depends(get_db),
) -> Response:
    try:
        filename, content = service.to_pdf(session, principal, report_id)
    except ReportNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": content_disposition(filename)},
    )


@router.get(
    "/{report_id}/email.eml",
    summary="Download the report as a ready-to-send email file",
    response_class=Response,
)
def download_eml(
    report_id: uuid.UUID,
    to: str = Query(description="Recipient address for the email file"),
    sender: str = Query(default="reports@localhost", description="From address written into the file"),
    note: str | None = Query(default=None),
    principal: Principal = Depends(require_permission("analytics.read")),
    session: Session = Depends(get_db),
) -> Response:
    if "@" not in to or "@" not in sender:
        raise HTTPException(status_code=422, detail="Both addresses must look like email addresses.")
    try:
        filename, content = service.to_eml(
            session, principal, report_id, sender=sender, recipient=to, note=note
        )
    except ReportNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return Response(
        content=content,
        media_type="message/rfc822",
        headers={"Content-Disposition": content_disposition(filename)},
    )


class SendRequest(BaseModel):
    to: str = Field(min_length=3, max_length=320)
    note: str | None = Field(default=None, max_length=2000)


@router.post("/{report_id}/send", summary="Email a report, if SMTP is configured")
def send_report(
    report_id: uuid.UUID,
    payload: SendRequest,
    principal: Principal = Depends(require_permission("analytics.read")),
    session: Session = Depends(get_db),
) -> dict:
    from app.modules.data.service import DataError
    from app.modules.reports.service import MailNotConfigured

    try:
        return service.send_report(
            session, principal, report_id, recipient=payload.to.strip(), note=payload.note
        )
    except ReportNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except MailNotConfigured as error:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "code": "smtp_not_configured",
                "message": str(error),
                "fallback": f"/api/v1/reports/{report_id}/email.eml?to={payload.to.strip()}",
            },
        )
    except DataError as error:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": error.code, "message": error.message},
        )
