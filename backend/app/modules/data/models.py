"""Data management schema: imported datasets, their columns and import runs.

Tenancy: every tenant-owned row carries ``organization_id`` (directly, or through
its parent dataset) so the service layer can scope every query the same way the
identity module does.

The uploaded file itself is never stored as a blob in this phase. What is stored
is the profile of the file (columns, types, counts, issues) and the accepted
rows in a normalised table, which keeps the database small and the upload path
auditable.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow

DATASET_STATUSES = ("uploaded", "profiled", "imported", "failed", "archived")
IMPORT_STATUSES = ("pending", "validated", "imported", "rejected")
COLUMN_TYPES = ("integer", "number", "date", "boolean", "text", "empty", "mixed")
ISSUE_TYPES = (
    "missing_value",
    "duplicate_row",
    "duplicate_key",
    "type_mismatch",
    "negative_value",
    "outlier",
    "unknown_column",
)


class Dataset(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One uploaded file, belonging to one organisation."""

    __tablename__ = "datasets"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False, default="text/csv")
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sheet_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    column_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="uploaded")
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    column_roles: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    columns: Mapped[list["DatasetColumn"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan", order_by="DatasetColumn.position"
    )
    runs: Mapped[list["ImportRun"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan"
    )
    rows: Mapped[list["DatasetRow"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan"
    )


class DatasetColumn(UUIDPrimaryKeyMixin, Base):
    """The profile of one column of one dataset."""

    __tablename__ = "dataset_columns"
    __table_args__ = (Index("ix_dataset_columns_dataset_position", "dataset_id", "position"),)

    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    detected_type: Mapped[str] = mapped_column(String(20), nullable=False, default="text")
    type_source: Mapped[str] = mapped_column(String(10), nullable=False, default="detected")
    null_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    distinct_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sample_values: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)

    dataset: Mapped[Dataset] = relationship(back_populates="columns")


class ImportRun(UUIDPrimaryKeyMixin, Base):
    """One validation and import attempt for a dataset."""

    __tablename__ = "import_runs"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    rows_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_accepted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_rejected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quality_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    report: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    dataset: Mapped[Dataset] = relationship(back_populates="runs")
    issues: Mapped[list["ImportIssue"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class ImportIssue(UUIDPrimaryKeyMixin, Base):
    """One problem found while validating an uploaded file."""

    __tablename__ = "import_issues"
    __table_args__ = (Index("ix_import_issues_run_type", "import_run_id", "issue_type"),)

    import_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("import_runs.id", ondelete="CASCADE"), nullable=False
    )
    row_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    column_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    issue_type: Mapped[str] = mapped_column(String(40), nullable=False)
    code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    params: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)

    run: Mapped[ImportRun] = relationship(back_populates="issues")


class DatasetRow(UUIDPrimaryKeyMixin, Base):
    """One accepted data row, stored as a list of values in column order.

    Rows are stored so the dashboard can compute real aggregates from the
    imported file instead of from a profile summary. Values are kept as text
    exactly as they were read; typing happens at analysis time, which keeps the
    raw import auditable.
    """

    __tablename__ = "dataset_rows"
    __table_args__ = (Index("ix_dataset_rows_dataset_row", "dataset_id", "row_number"),)

    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    values: Mapped[list[Any]] = mapped_column(JSON, nullable=False)

    dataset: Mapped[Dataset] = relationship(back_populates="rows")


class SavedView(UUIDPrimaryKeyMixin, Base):
    """A named dataset, period and comparison, kept for one organisation."""

    __tablename__ = "saved_views"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    period_start: Mapped[str | None] = mapped_column(String(10), nullable=True)
    period_end: Mapped[str | None] = mapped_column(String(10), nullable=True)
    compare: Mapped[str] = mapped_column(String(10), nullable=False, default="previous")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class Report(UUIDPrimaryKeyMixin, Base):
    """A stored report: the figures of one dataset and period, frozen at generation.

    The payload is a snapshot on purpose. A report that changed whenever the
    dataset changed would not be a report; this one keeps the numbers that were
    presented, so it can be read or downloaded later and still mean the same
    thing.
    """

    __tablename__ = "reports"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    period_start: Mapped[str | None] = mapped_column(String(10), nullable=True)
    period_end: Mapped[str | None] = mapped_column(String(10), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


SOURCE_KINDS = ("postgresql", "mysql", "sqlite")


class DataSource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A database this organisation reads from, with its credentials encrypted.

    The password is never stored in clear text and is never returned by the API.
    ``last_test_at`` and ``last_test_ok`` record what happened the last time
    someone asked the source to prove it is reachable, so the screen can show a
    real state instead of an assumption.
    """

    __tablename__ = "data_sources"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    host: Mapped[str | None] = mapped_column(String(255), nullable=True)
    port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    database: Mapped[str] = mapped_column(String(200), nullable=False)
    username: Mapped[str | None] = mapped_column(String(200), nullable=True)
    password_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    options: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_test_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class SyncSchedule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A source read that repeats on a clock and lands in one dataset.

    The schedule stores what to read and where it lands, never the credentials:
    the source keeps those. ``next_run_at`` is the only thing the worker reads,
    so a run that never happens is visible as a time that has passed.
    """

    __tablename__ = "sync_schedules"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    table_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    query: Mapped[str | None] = mapped_column(Text, nullable=True)
    max_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=20000)
    interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=1440)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    last_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    last_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class SavedQuery(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A query a person built and kept: what to group by, what to aggregate.

    The spec is stored as written, with the columns checked against the dataset
    when it is saved, so a saved query cannot silently change meaning when the
    dataset is re-imported with different columns.
    """

    __tablename__ = "saved_queries"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


class KpiDefinition(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A KPI a person defined: what it measures, its target, and who owns it.

    The definition is the current version. Every change writes an immutable
    snapshot into ``kpi_versions``, so the history of what a KPI meant at any
    point can be read back instead of reconstructed.
    """

    __tablename__ = "kpi_definitions"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    owner_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    department: Mapped[str | None] = mapped_column(String(120), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(20), nullable=True)
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    target: Mapped[float | None] = mapped_column(Float, nullable=True)
    direction: Mapped[str] = mapped_column(String(20), nullable=False, default="higher_is_better")
    warning_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    critical_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class KpiVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One immutable snapshot of a KPI definition."""

    __tablename__ = "kpi_versions"

    kpi_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("kpi_definitions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    changed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class ForecastFit(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One model fitted and scored against a holdout window.

    The registry exists so a forecast can be explained later: which models were
    tried, the parameters each was fitted with, the error it measured, and which
    one was chosen. Nothing here is recomputed on read.
    """

    __tablename__ = "forecast_fits"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    model: Mapped[str] = mapped_column(String(40), nullable=False)
    parameters: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    mae: Mapped[float | None] = mapped_column(Float, nullable=True)
    mape: Mapped[float | None] = mapped_column(Float, nullable=True)
    holdout: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    periods: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chosen: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Scenario(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A saved set of assumptions, so two of them can be compared.

    A scenario stores the inputs of a plan - budget, storage limit, periods -
    and nothing about its result: the outcome is recomputed when it is compared,
    so a saved scenario cannot show a stale number.
    """

    __tablename__ = "scenarios"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    assumptions: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
