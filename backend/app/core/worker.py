"""The background worker that runs due synchronisation schedules.

One daemon thread, started with the app, that asks the database every
``sync_worker_interval_seconds`` whether any schedule is due. It holds no state
of its own: everything it needs is in the ``sync_schedules`` table, so a
restart picks up exactly where the last run stopped.

It is deliberately small. A worker that cannot be reasoned about is worse than
no worker, and a schedule that fails is recorded as a failure with its reason
rather than retried in a loop.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from sqlalchemy.orm import sessionmaker

logger = logging.getLogger("dahema.worker")

_stop = threading.Event()
_thread: threading.Thread | None = None


def run_once(session_factory: sessionmaker) -> list[dict[str, Any]]:
    """Run every schedule that is due, in its own transaction."""

    from app.modules.data.sync import run_due

    session = session_factory()
    try:
        results = run_due(session)
        session.commit()
        return results
    except Exception as error:  # noqa: BLE001 - the worker must not die on one bad run
        session.rollback()
        logger.warning("sync worker pass failed: %s", str(error).splitlines()[0][:300])
        return []
    finally:
        session.close()


def _loop(session_factory: sessionmaker, interval_seconds: int) -> None:
    while not _stop.wait(interval_seconds):
        results = run_once(session_factory)
        if results:
            logger.info("sync worker ran %d schedule(s)", len(results))


def start(session_factory: sessionmaker, interval_seconds: int = 60) -> None:
    global _thread
    if _thread is not None and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(
        target=_loop,
        args=(session_factory, max(5, int(interval_seconds))),
        name="dahema-sync-worker",
        daemon=True,
    )
    _thread.start()
    logger.info("sync worker started, checking every %ss", interval_seconds)


def stop() -> None:
    global _thread
    _stop.set()
    if _thread is not None:
        _thread.join(timeout=5)
        _thread = None
