"""Apply the permission catalogue and the system roles to the configured database.

Run after the migrations:

    python -m alembic upgrade head
    python scripts/seed_reference_data.py

Idempotent: running it again creates nothing new.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.db.session import get_session_factory  # noqa: E402
from app.modules.identity.seed import seed_reference_data  # noqa: E402


def main() -> int:
    factory = get_session_factory()
    with factory() as session:
        report = seed_reference_data(session)
        session.commit()
    print(f"permissions created: {report.permissions_created}")
    print(f"system roles created: {report.roles_created}")
    print(f"role grants created: {report.grants_created}")
    if report.created_permission_codes:
        print("new permissions: " + ", ".join(report.created_permission_codes))
    if report.created_role_slugs:
        print("new roles: " + ", ".join(report.created_role_slugs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
