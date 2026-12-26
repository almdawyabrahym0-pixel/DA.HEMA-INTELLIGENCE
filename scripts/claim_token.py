"""Set or rotate the break-glass claim token.

The value lives in ``install_settings`` under the key ``claim_token``. Nothing
here prints it: either it is read from a file and written to the database, or it
is generated, written to the database and to a file for the vault.

    python scripts/claim_token.py --from-file /tmp/token
    python scripts/claim_token.py --generate --to-file /tmp/new-token

Rotating is the same command again: the row is replaced and the old value stops
opening anything the moment the new one is written. Deleting the row closes the
token route completely.
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from pathlib import Path

from sqlalchemy import text

from app.core.config import get_settings
from app.db.engine import build_engine

KEY = "claim_token"


def main() -> int:
    parser = argparse.ArgumentParser(description="Set the claim token held in the database.")
    parser.add_argument("--from-file", help="read the value from this file")
    parser.add_argument("--generate", action="store_true", help="make a new random value")
    parser.add_argument("--to-file", help="write a generated value here, mode 0600, for the vault")
    args = parser.parse_args()

    if bool(args.from_file) == bool(args.generate):
        parser.error("pass exactly one of --from-file or --generate")

    if args.generate:
        if not args.to_file:
            parser.error("--generate needs --to-file so the value is never printed")
        value = secrets.token_urlsafe(48)
        path = Path(args.to_file)
        path.write_text(value, encoding="utf-8")
        os.chmod(path, 0o600)
    else:
        value = Path(args.from_file).read_text(encoding="utf-8").strip()

    if len(value) < 24:
        print("[claim] refusing a token shorter than 24 characters")
        return 2

    engine = build_engine(get_settings())
    with engine.begin() as connection:
        now = "now()" if connection.dialect.name != "sqlite" else "CURRENT_TIMESTAMP"
        found = connection.execute(
            text("select key from install_settings where key = :key"), {"key": KEY}
        ).first()
        if found is None:
            connection.execute(
                text(
                    "insert into install_settings (key, value, updated_at)"
                    f" values (:key, :value, {now})"
                ),
                {"key": KEY, "value": value},
            )
        else:
            connection.execute(
                text(
                    "update install_settings set value = :value,"
                    f" updated_at = {now} where key = :key"
                ),
                {"key": KEY, "value": value},
            )
    print("[claim] the token in the database is now the one you supplied")
    return 0


if __name__ == "__main__":
    sys.exit(main())
