"""Database integrity: rollback, cascades, required columns, and size.

The identity constraints are covered in test_schema_constraints.py. This file
covers what happens across the newer tables: a write that fails halfway leaves
nothing, deleting a parent removes what hangs from it, a required column cannot
be left empty, an orphan row is refused, and a few thousand rows still behave.
"""

from __future__ import annotations

import time
import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.modules.data.models import Dataset, DatasetRow, Report
from app.modules.decisions.models import Decision
from app.modules.delivery.models import ReportSchedule
from app.modules.notifications.models import Notification


def test_a_write_that_fails_halfway_leaves_nothing(session, make_org):
    organization = make_org("rollback-co", "Rollback Co")
    session.commit()
    before = session.scalar(select(text("count(*)")).select_from(Dataset))
    session.add(
        Dataset(
            organization_id=organization.id,
            name="Will not survive",
            source_filename="x.csv",
            status="ready",
        )
    )
    session.flush()
    session.rollback()
    after = session.scalar(select(text("count(*)")).select_from(Dataset))
    assert after == before


def test_deleting_an_organization_removes_its_decisions(session, make_org):
    organization = make_org("cascade-co", "Cascade Co")
    session.flush()
    decision = Decision(
        organization_id=organization.id,
        kind="restock",
        title="Gone with the organisation",
        summary="s",
        payload={"quantity": 1},
        status="proposed",
    )
    session.add(decision)
    session.commit()
    session.delete(organization)
    session.commit()
    remaining = session.scalars(select(Decision).where(Decision.id == decision.id)).first()
    assert remaining is None


def test_deleting_a_decision_removes_its_notifications(session, make_org):
    organization = make_org("notif-cascade", "Notif Cascade")
    session.flush()
    decision = Decision(
        organization_id=organization.id,
        kind="restock",
        title="With a notification",
        summary="s",
        payload={},
        status="proposed",
    )
    session.add(decision)
    session.flush()
    notification = Notification(
        organization_id=organization.id,
        kind="decision_waiting",
        subject="A decision is waiting",
        body="body",
        decision_id=decision.id,
        status="queued",
    )
    session.add(notification)
    session.commit()
    session.delete(decision)
    session.commit()
    remaining = session.scalars(
        select(Notification).where(Notification.id == notification.id)
    ).first()
    assert remaining is None


def test_deleting_a_report_removes_its_schedules(session, make_org):
    from app.modules.data.models import Dataset

    organization = make_org("sched-cascade", "Sched Cascade")
    session.flush()
    dataset = Dataset(
        organization_id=organization.id,
        name="D",
        source_filename="d.csv",
        status="ready",
    )
    session.add(dataset)
    session.flush()
    report = Report(organization_id=organization.id, dataset_id=dataset.id, name="R", payload={})
    session.add(report)
    session.flush()
    schedule = ReportSchedule(
        organization_id=organization.id,
        report_id=report.id,
        name="Weekly",
        recipients=["a@b.test"],
        interval_hours=24,
        next_run_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
    )
    session.add(schedule)
    session.commit()
    session.delete(report)
    session.commit()
    remaining = session.scalars(
        select(ReportSchedule).where(ReportSchedule.id == schedule.id)
    ).first()
    assert remaining is None


def test_a_dataset_without_a_name_is_refused(session, make_org):
    organization = make_org("null-co", "Null Co")
    session.flush()
    session.add(
        Dataset(
            organization_id=organization.id,
            name=None,
            source_filename="x.csv",
            status="ready",
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_a_dataset_for_an_unknown_organization_is_refused(session):
    session.add(
        Dataset(
            organization_id=uuid.uuid4(),
            name="Orphan",
            source_filename="x.csv",
            status="ready",
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_a_duplicate_webhook_secret_is_refused(session, make_org):
    from app.modules.webhooks.models import Webhook

    organization = make_org("hook-unique", "Hook Unique")
    session.flush()
    for _ in range(2):
        session.add(
            Webhook(
                organization_id=organization.id,
                url="https://93.184.216.34/hook",
                secret="same-secret",
                events=["decision.approved"],
            )
        )
    # BUG-009 was fixed by a unique index, and this test was written to fail the
    # moment that happened (its message said so). It now asserts the constraint:
    # two endpoints may not share a signing secret, because either one could then
    # forge the other's signatures.
    try:
        session.flush()
        shared = True
    except IntegrityError:
        shared = False
    session.rollback()
    assert shared is False, "the schema stopped enforcing unique webhook secrets (BUG-009 regressed)"


def test_a_few_thousand_rows_are_written_and_read_quickly(session, make_org):
    organization = make_org("volume-co", "Volume Co")
    session.flush()
    dataset = Dataset(
        organization_id=organization.id,
        name="Volume",
        source_filename="v.csv",
        column_count=3,
        status="ready",
    )
    session.add(dataset)
    session.flush()
    rows = 5000
    started = time.perf_counter()
    session.bulk_save_objects(
        [
            DatasetRow(dataset_id=dataset.id, row_number=index, values=["a", "b", str(index)])
            for index in range(rows)
        ]
    )
    session.commit()
    write_seconds = time.perf_counter() - started

    started = time.perf_counter()
    fetched = session.scalars(
        select(DatasetRow).where(DatasetRow.dataset_id == dataset.id).order_by(DatasetRow.row_number)
    ).all()
    read_seconds = time.perf_counter() - started

    assert len(fetched) == rows
    # These bounds are generous on purpose: they catch a collapse, not a slow day.
    assert write_seconds < 20, "writing %d rows took %.2fs" % (rows, write_seconds)
    assert read_seconds < 5, "reading %d rows took %.2fs" % (rows, read_seconds)
    print("\nvolume: %d rows written in %.2fs, read in %.2fs" % (rows, write_seconds, read_seconds))
