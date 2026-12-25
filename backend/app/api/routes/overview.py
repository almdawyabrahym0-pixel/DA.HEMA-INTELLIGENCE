"""The organisation at a glance: counts that are all computed, never typed in."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.routes.health import storage_is_persistent
from app.core.config import get_settings
from app.modules.audit.models import AuditLog
from app.modules.data.models import Dataset, DatasetColumn, ForecastFit, ImportRun, Report
from app.modules.decisions.models import Decision
from app.modules.identity.access import Principal
from app.modules.identity.auth import resolve_principal  # noqa: F401  (kept for clarity)
from app.api.deps import current_principal

router = APIRouter(tags=["overview"])

PENDING = ("proposed", "approved")


@router.get("/overview", summary="The organisation at a glance")
def overview(
    principal: Principal = Depends(current_principal),
    session: Session = Depends(get_db),
) -> dict:
    """Every number here is counted from this organisation's rows.

    A number that cannot be computed is ``null``, never zero: the page shows
    "Not available" instead of a figure nobody measured.
    """

    organization_id = principal.organization_id

    datasets = int(
        session.scalar(
            select(func.count()).select_from(Dataset).where(Dataset.organization_id == organization_id)
        )
        or 0
    )
    rows = int(
        session.scalar(
            select(func.coalesce(func.sum(Dataset.row_count), 0)).where(
                Dataset.organization_id == organization_id
            )
        )
        or 0
    )
    # The score belongs to the import run that measured it, not to the dataset,
    # so the overview averages each dataset's most recent measured score.
    scores = []
    for dataset in session.scalars(
        select(Dataset).where(Dataset.organization_id == organization_id)
    ):
        run = session.scalars(
            select(ImportRun)
            .where(ImportRun.dataset_id == dataset.id, ImportRun.quality_score.is_not(None))
            .order_by(ImportRun.created_at.desc())
            .limit(1)
        ).first()
        if run is not None:
            scores.append(float(run.quality_score))
    quality = round(sum(scores) / len(scores), 1) if scores else None

    reports = int(
        session.scalar(
            select(func.count()).select_from(Report).where(Report.organization_id == organization_id)
        )
        or 0
    )
    pending = int(
        session.scalar(
            select(func.count())
            .select_from(Decision)
            .where(Decision.organization_id == organization_id, Decision.status.in_(PENDING))
        )
        or 0
    )
    dated = int(
        session.scalar(
            select(func.count(func.distinct(DatasetColumn.dataset_id)))
            .select_from(DatasetColumn)
            .join(Dataset, Dataset.id == DatasetColumn.dataset_id)
            .where(Dataset.organization_id == organization_id, DatasetColumn.detected_type == "date")
        )
        or 0
    )
    fitted = int(
        session.scalar(
            select(func.count()).select_from(ForecastFit).where(ForecastFit.organization_id == organization_id)
        )
        or 0
    )

    activity = [
        {
            "action": entry.action,
            "entity_type": entry.entity_type,
            "created_at": entry.created_at.isoformat() if entry.created_at else None,
        }
        for entry in session.scalars(
            select(AuditLog)
            .where(AuditLog.organization_id == organization_id)
            .order_by(AuditLog.created_at.desc())
            .limit(5)
        )
    ]

    database_ok = True
    try:
        session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - the point is to report it, not to crash
        database_ok = False

    settings = get_settings()
    return {
        "datasets": datasets,
        "rows": rows,
        "quality_score": quality,
        "reports": reports,
        "decisions_pending": pending,
        "datasets_with_dates": dated,
        "forecasts_run": fitted,
        "activity": activity,
        "health": {
            "database": database_ok,
            "version": settings.version,
            "environment": settings.environment,
            # What the status line is allowed to claim: the engine that actually
            # answered, and whether its storage outlives a deploy. The
            # environment name is a deployment setting, and on the hosted
            # service it was still "local", which read as a test box on a
            # production site.
            "engine": session.get_bind().url.get_backend_name(),
            "persistent": storage_is_persistent(session.get_bind()),
        },
    }
