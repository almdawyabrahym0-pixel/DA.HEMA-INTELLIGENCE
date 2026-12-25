"""One alert, raised when a KPI measures at a level someone set."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

OPEN = "open"
ACKNOWLEDGED = "acknowledged"


class AlertEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A measured breach, kept after it is acknowledged.

    The levels are not copied here: they are the KPI's own warning and critical
    levels, read at the moment of the sweep. Storing a second set of numbers
    would let the alert and the KPI disagree about the same measurement.
    """

    __tablename__ = "alert_events"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kpi_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("kpi_definitions.id", ondelete="CASCADE"), nullable=True, index=True
    )
    kpi_name: Mapped[str] = mapped_column(String(200), nullable=False)
    level: Mapped[str] = mapped_column(String(20), nullable=False)
    observed_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    target: Mapped[float | None] = mapped_column(Float, nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(String(20), nullable=False, default=OPEN)
    acknowledged_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
