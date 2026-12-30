"""Reports: a set of figures frozen at generation, readable and downloadable.

A report snapshots what the analytics and forecasting layers computed for one
dataset and one period. Downloading it later returns the same numbers even if
the dataset has changed since, which is the whole point of keeping a report.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit
from app.modules.data import service as data_service
from app.core.config import get_settings
from app.modules.data.service import DataError
from app.modules.data.models import Report
from app.modules.identity.access import Principal, enforce_permission


# The parts of a report that can be left out. The header - dataset, source file,
# period, when it was generated - is not a section: a report without it cannot
# be identified, so it is always written.
SECTIONS = ("kpis", "forecast", "quality")


class ReportError(ValueError):
    """A report was asked for with something it cannot do."""


def sections_of(payload: dict[str, Any]) -> set[str]:
    """Which sections a stored report carries. Absent means all of them."""

    chosen = payload.get("sections")
    if isinstance(chosen, list) and chosen:
        return {str(item) for item in chosen}
    return set(SECTIONS)


class ReportNotFoundError(LookupError):
    """The report does not exist, or it belongs to another organisation."""


def _local_stamp(session: Session, principal: Principal, when: datetime, fmt: str = "%Y-%m-%d %H:%M") -> str:
    """A report's own timestamp, in the timezone saved in Settings.

    The stored time is UTC, so a report generated at 17:22 in Cairo printed
    15:22 beside a page that showed 17:22 (sweep item 8).
    """

    zone = "UTC"
    try:
        from app.modules.identity import preferences as preference_service

        zone = str(preference_service.read(session, principal).get("timezone") or "UTC")
    except Exception:  # noqa: BLE001 - a missing preference is UTC, never a crash
        zone = "UTC"
    try:
        from zoneinfo import ZoneInfo

        target = ZoneInfo(zone)
    except Exception:  # noqa: BLE001 - an unknown zone falls back to UTC
        target = timezone.utc
    moment = when if when.tzinfo is not None else when.replace(tzinfo=timezone.utc)
    return moment.astimezone(target).strftime(fmt)


def _slug(text: str) -> str:
    keep = [character if character.isalnum() else "-" for character in text.strip().lower()]
    slug = "".join(keep).strip("-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug or "report"


def generate(
    session: Session,
    principal: Principal,
    dataset_id: uuid.UUID,
    *,
    name: str,
    start: "date | None" = None,
    end: "date | None" = None,
    lang: str = "en",
    sections: list[str] | None = None,
) -> Report:
    """Compute the figures once and store them as a report.

    The language is frozen with the figures: a report made from an Arabic page
    reads in Arabic, and the same report downloaded a month later reads the
    same way (the PDF's own headings follow it too).
    """

    enforce_permission(session, principal, "data.import", entity_type="report")

    chosen = [str(item).strip().lower() for item in (SECTIONS if sections is None else sections)]
    unknown = [item for item in chosen if item not in SECTIONS]
    if unknown:
        raise ReportError(
            "Unknown report section: " + ", ".join(sorted(unknown))
            + ". The sections are " + ", ".join(SECTIONS) + "."
        )
    chosen = [name for name in SECTIONS if name in chosen]
    if not chosen:
        raise ReportError("A report needs at least one section.")

    analytics = data_service.analytics(
        session, principal, dataset_id, start=start, end=end, compare="previous", lang=lang
    )
    try:
        forecast = data_service.forecast(session, principal, dataset_id, periods=3, holdout=3)
    except data_service.DataError as error:
        forecast = {"unavailable_reason": str(error)}

    dataset = data_service.get_dataset(session, principal, dataset_id)
    run = data_service.latest_run(session, dataset)
    profile = (run.report if run and isinstance(run.report, dict) else {}) or {}
    payload: dict[str, Any] = {
        "language": lang,
        "sections": chosen,
        "dataset_name": dataset.name,
        "source_file": dataset.source_filename,
        "period": analytics["period"],
        "comparison": analytics["comparison"],
        "kpis": analytics["kpis"],
        "series": analytics["series"],
        "forecast": forecast,
        "quality": {
            "score": run.quality_score if run else None,
            "rows": run.rows_accepted if run else None,
            "missing_cells": profile.get("missing_cells"),
            "duplicate_rows": profile.get("duplicate_rows"),
            "rows_total": run.rows_total if run else None,
        },
    }
    report = Report(
        organization_id=principal.organization_id,
        dataset_id=dataset.id,
        created_by_user_id=principal.user_id,
        name=name.strip()[:160] or f"{dataset.name} report",
        period_start=start.isoformat() if start else None,
        period_end=end.isoformat() if end else None,
        payload=payload,
    )
    session.add(report)
    session.flush()
    record_audit(
        session,
        action="report.generated",
        entity_type="report",
        entity_id=report.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"dataset_id": str(dataset.id), "kpis": len(payload["kpis"])},
    )
    session.commit()
    return report


def list_reports(
    session: Session,
    principal: Principal,
    *,
    limit: int = 50,
    cursor: tuple[datetime, uuid.UUID] | None = None,
) -> list[Report]:
    """Newest first, with an optional keyset position for the next page."""
    enforce_permission(session, principal, "analytics.read", entity_type="report")
    query = select(Report).where(Report.organization_id == principal.organization_id)
    if cursor is not None:
        seen_at, seen_id = cursor
        query = query.where(
            or_(
                Report.created_at < seen_at,
                and_(Report.created_at == seen_at, Report.id < seen_id),
            )
        )
    return list(
        session.scalars(query.order_by(Report.created_at.desc(), Report.id.desc()).limit(limit))
    )


def get_report(session: Session, principal: Principal, report_id: uuid.UUID) -> Report:
    enforce_permission(session, principal, "analytics.read", entity_type="report")
    report = session.scalar(
        select(Report).where(
            Report.id == report_id,
            Report.organization_id == principal.organization_id,
        )
    )
    if report is None:
        raise ReportNotFoundError("Report not found.")
    return report


def delete_report(session: Session, principal: Principal, report_id: uuid.UUID) -> None:
    enforce_permission(session, principal, "data.import", entity_type="report")
    report = session.scalar(
        select(Report).where(
            Report.id == report_id,
            Report.organization_id == principal.organization_id,
        )
    )
    if report is None:
        raise ReportNotFoundError("Report not found.")
    session.delete(report)
    record_audit(
        session,
        action="report.deleted",
        entity_type="report",
        entity_id=report_id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"name": report.name},
    )
    session.commit()


def _payload_for_sections(payload: dict[str, Any]) -> dict[str, Any]:
    """The payload the PDF writer sees: the sections this report carries.

    The writer has no idea a report can be partial, and it does not need one:
    a section that was left out arrives empty and is not drawn.
    """

    chosen = sections_of(payload)
    filtered = dict(payload)
    if "kpis" not in chosen:
        filtered["kpis"] = []
    if "forecast" not in chosen:
        filtered["forecast"] = {}
    if "quality" not in chosen:
        filtered["quality"] = {}
    return filtered


def to_pdf(session: Session, principal: Principal, report_id: uuid.UUID) -> tuple[str, bytes]:
    """The report as a PDF file, written by this project's own PDF writer."""

    from app.modules.reports.pdf import render_report

    report = get_report(session, principal, report_id)
    period = (
        "all data"
        if not report.period_start and not report.period_end
        else "%s to %s" % (report.period_start or "start", report.period_end or "end")
    )
    data = render_report(
        _payload_for_sections(report.payload),
        report_name=report.name,
        generated_at=_local_stamp(session, principal, report.created_at),
        period=period,
    )
    record_audit(
        session,
        action="report.downloaded",
        entity_type="report",
        entity_id=report.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"format": "pdf"},
    )
    session.commit()
    return f"{_slug(report.name)}.pdf", data


from app.modules.notifications.email import (  # noqa: E402
    MailNotConfigured,
    MailSendFailed,
    configured as mail_configured,
    not_configured_message,
    send as send_mail,
    sender_address,
)


def _build_message(
    report,
    *,
    sender: str,
    recipient: str,
    note: str | None = None,
    stamp: str | None = None,
):
    from email.message import EmailMessage

    from app.modules.reports.pdf import render_report

    payload = report.payload
    period = (
        "all data"
        if not report.period_start and not report.period_end
        else "%s to %s" % (report.period_start or "start", report.period_end or "end")
    )
    pdf = render_report(
        payload,
        report_name=report.name,
        generated_at=stamp or report.created_at.strftime("%Y-%m-%d %H:%M"),
        period=period,
    )
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = "Report: " + report.name
    lines = [
        note.strip() if note else "",
        "",
        "Report: " + report.name,
        "Dataset: " + str(payload.get("dataset_name", "")),
        "Source file: " + str(payload.get("source_file", "")),
        "Period: " + period,
        "Generated: " + (stamp or report.created_at.strftime("%Y-%m-%d %H:%M")),
        "",
        "Key figures:",
    ]
    for item in payload.get("kpis") or []:
        value = item.get("value")
        shown = "Not available" if value is None else str(value)
        lines.append("  - %s: %s" % (item.get("label") or item.get("code"), shown))
    forecast = payload.get("forecast") or {}
    lines.append("")
    if forecast.get("forecast"):
        lines.append("Forecast (" + str(forecast.get("chosen")) + "):")
        for point in forecast["forecast"]:
            lines.append("  - %s: %s" % (point.get("period"), point.get("value")))
    if forecast.get("note"):
        lines.append(str(forecast["note"]))
    lines.append("")
    lines.append("The full report is attached as a PDF.")
    message.set_content("\n".join([line for line in lines if line is not None]).strip() + "\n")
    message.add_attachment(
        pdf, maintype="application", subtype="pdf", filename=_slug(report.name) + ".pdf"
    )
    return message


def send_report(
    session: Session,
    principal: Principal,
    report_id: uuid.UUID,
    *,
    recipient: str,
    note: str | None = None,
) -> dict[str, Any]:
    """Send a report by email, through whichever transport this host allows."""

    report = get_report(session, principal, report_id)
    if not mail_configured():
        raise MailNotConfigured(not_configured_message())
    if "@" not in recipient:
        raise DataError("invalid_recipient", "That does not look like an email address.")

    settings = get_settings()
    sender = sender_address(settings)
    message = _build_message(
        report,
        sender=sender,
        recipient=recipient,
        note=note,
        stamp=_local_stamp(session, principal, report.created_at),
    )
    try:
        delivery = send_mail(message)
    except MailSendFailed as error:
        record_audit(
            session,
            action="report.emailed",
            entity_type="report",
            entity_id=report.id,
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            payload={"recipient": recipient, "status": "failed", "reason": str(error)[:300]},
        )
        session.commit()
        raise DataError("send_failed", str(error)) from error

    record_audit(
        session,
        action="report.emailed",
        entity_type="report",
        entity_id=report.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"recipient": recipient, "status": "sent", "provider": delivery.provider},
    )
    session.commit()
    return {
        "status": "sent",
        "recipient": recipient,
        "report": report.name,
        "provider": delivery.provider,
    }


def to_eml(
    session: Session,
    principal: Principal,
    report_id: uuid.UUID,
    *,
    sender: str,
    recipient: str,
    note: str | None = None,
) -> tuple[str, bytes]:
    """A ready-to-send email file: the summary in the body, the PDF attached.

    Nothing is transmitted here. The file is handed to a mail client, which is
    the only way to deliver without a mail server this project does not have.
    """

    report = get_report(session, principal, report_id)
    message = _build_message(
        report,
        sender=sender,
        recipient=recipient,
        note=note,
        stamp=_local_stamp(session, principal, report.created_at),
    )
    record_audit(
        session,
        action="report.exported_eml",
        entity_type="report",
        entity_id=report.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"recipient": recipient},
    )
    session.commit()
    return _slug(report.name) + ".eml", bytes(message)


def _csv_bytes(rows: list[list[Any]]) -> bytes:
    import csv
    import io

    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    for row in rows:
        writer.writerow(["" if value is None else value for value in row])
    return buffer.getvalue().encode("utf-8")


def to_csv(session: Session, principal: Principal, report_id: uuid.UUID) -> tuple[str, bytes]:
    report = get_report(session, principal, report_id)
    payload = report.payload
    rows: list[list[Any]] = [["Report", report.name], ["Dataset", payload["dataset_name"]]]
    rows.append(["Source file", payload["source_file"]])
    rows.append(["Period start", report.period_start or "all data"])
    rows.append(["Period end", report.period_end or "all data"])
    rows.append(["Generated at", _local_stamp(session, principal, report.created_at)])
    chosen = sections_of(payload)
    quality = payload.get("quality") or {}
    if "quality" in chosen:
        rows.append(["Quality score", quality.get("score")])
        rows.append(["Rows", quality.get("rows")])
    rows.append([])
    if "kpis" in chosen:
        rows.append(["code", "label", "value", "unit", "previous_value", "change_percent", "definition", "formula", "columns"])
    for item in payload["kpis"] if "kpis" in chosen else []:
        rows.append(
            [
                item.get("code"),
                item.get("name") or item.get("label"),
                item.get("value"),
                item.get("unit"),
                item.get("previous_value"),
                item.get("change_percent"),
                item.get("definition"),
                item.get("formula"),
                ", ".join(item.get("columns_used") or item.get("columns") or []),
            ]
        )
    forecast = payload.get("forecast") or {}
    rows.append([])
    if "forecast" not in chosen:
        pass
    elif forecast.get("forecast"):
        rows.append(["forecast_model", forecast.get("chosen")])
        rows.append(["forecast_period", "value", "low", "high"])
        for point in forecast["forecast"]:
            rows.append([point.get("period"), point.get("value"), point.get("low"), point.get("high")])
        rows.append(["forecast_note", forecast.get("note")])
    else:
        rows.append(["forecast", forecast.get("unavailable_reason") or "not available"])
        if forecast.get("note"):
            rows.append(["forecast_note", forecast.get("note")])
    record_audit(
        session,
        action="report.downloaded",
        entity_type="report",
        entity_id=report.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"format": "csv"},
    )
    session.commit()
    return f"{_slug(report.name)}.csv", _csv_bytes(rows)


def to_xlsx(session: Session, principal: Principal, report_id: uuid.UUID) -> tuple[str, bytes]:
    """An Excel workbook: summary, KPIs and forecast, one sheet each."""

    import io

    from openpyxl import Workbook

    report = get_report(session, principal, report_id)
    payload = report.payload
    quality = payload.get("quality") or {}
    forecast = payload.get("forecast") or {}

    book = Workbook()
    summary = book.active
    summary.title = "Summary"
    summary.append(["Report", report.name])
    summary.append(["Dataset", payload["dataset_name"]])
    summary.append(["Source file", payload["source_file"]])
    summary.append(["Period start", report.period_start or "all data"])
    summary.append(["Period end", report.period_end or "all data"])
    summary.append(["Generated at", _local_stamp(session, principal, report.created_at)])
    chosen = sections_of(payload)
    if "quality" in chosen:
        summary.append(["Quality score", quality.get("score")])
        summary.append(["Rows", quality.get("rows")])
    summary.append([])
    if "forecast" in chosen:
        summary.append(["Note", "A forecast is a projection with a measured error, not a fact."])

    kpis = book.create_sheet("KPIs")
    kpis.append(["code", "label", "value", "unit", "previous_value", "change_percent", "definition", "formula", "columns"])
    for item in payload["kpis"] if "kpis" in chosen else []:
        kpis.append(
            [
                item.get("code"),
                item.get("name") or item.get("label"),
                item.get("value"),
                item.get("unit"),
                item.get("previous_value"),
                item.get("change_percent"),
                item.get("definition"),
                item.get("formula"),
                ", ".join(item.get("columns_used") or item.get("columns") or []),
            ]
        )

    sheet = book.create_sheet("Forecast")
    if "forecast" not in chosen:
        sheet.append(["forecast", "not included in this report"])
    elif forecast.get("forecast"):
        sheet.append(["model", forecast.get("chosen")])
        sheet.append(["period", "value", "low", "high"])
        for point in forecast["forecast"]:
            sheet.append([point.get("period"), point.get("value"), point.get("low"), point.get("high")])
        sheet.append([])
        sheet.append(["note", forecast.get("note")])
        for item in forecast.get("models") or []:
            sheet.append(["model_score", item.get("name"), item.get("mae"), item.get("mape")])
    else:
        sheet.append(["forecast", forecast.get("unavailable_reason") or "not available"])

    buffer = io.BytesIO()
    book.save(buffer)
    record_audit(
        session,
        action="report.downloaded",
        entity_type="report",
        entity_id=report.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"format": "xlsx"},
    )
    session.commit()
    return f"{_slug(report.name)}.xlsx", buffer.getvalue()
