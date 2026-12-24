"""Create the first organisation and its owner account.

Run it once, from the project folder:

    .venv\\Scripts\\python.exe scripts\\create_owner.py      (Windows)
    .venv/bin/python scripts/create_owner.py                (Linux)

It asks for an email, a name, an organisation name and a password. The password
is typed twice, never echoed, never written to a file and never passed on a
command line. Running it again with the same email changes nothing: it refuses
to overwrite an existing account.

For an automated run, the password can be piped in with --password-stdin; it is
read from standard input, not from an argument.
"""

from __future__ import annotations

import argparse
import getpass
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import select  # noqa: E402

from app.db.session import get_session_factory  # noqa: E402
from app.modules.identity.auth import (  # noqa: E402
    AccountNotFoundError,
    create_organization,
    create_user,
    normalize_email,
    reset_password,
)
from app.modules.identity.models import User  # noqa: E402
from app.modules.identity.security import MIN_PASSWORD_LENGTH  # noqa: E402


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "organisation"


def _ask(prompt: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default else ""
    answer = input(f"{prompt}{suffix}: ").strip()
    return answer or (default or "")


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        password = sys.stdin.readline().rstrip("\n")
        if not password:
            raise SystemExit("No password was piped in.")
        return password

    while True:
        first = getpass.getpass("Password (not shown): ")
        if len(first) < MIN_PASSWORD_LENGTH:
            print(f"  Too short: use at least {MIN_PASSWORD_LENGTH} characters.")
            continue
        second = getpass.getpass("Repeat the password: ")
        if first != second:
            print("  The two passwords do not match. Try again.")
            continue
        return first


def main() -> int:
    parser = argparse.ArgumentParser(description="Create the first owner account.")
    parser.add_argument("--email")
    parser.add_argument("--name", dest="full_name")
    parser.add_argument("--org", dest="organization_name")
    parser.add_argument("--password-stdin", action="store_true")
    parser.add_argument(
        "--reset-password",
        action="store_true",
        help="change the password of an existing account and close its sessions",
    )
    args = parser.parse_args()

    email = args.email or _ask("Email")
    try:
        email = normalize_email(email)
    except ValueError as error:
        print(f"That is not an email address: {error}")
        return 2

    factory = get_session_factory()

    if args.reset_password:
        with factory() as session:
            password = _read_password(args.password_stdin)
            try:
                user = reset_password(session, email=email, new_password=password)
            except AccountNotFoundError:
                print()
                print(f"There is no account for {email} in this database.")
                print("Nothing was changed. Check the email, or create the account first.")
                return 1
            session.commit()
        print()
        print(f"Password changed for {user.email}.")
        print("Every open session for that account was signed out.")
        print("Sign in again with the new password.")
        return 0

    full_name = args.full_name or _ask("Your name")
    organization_name = args.organization_name or _ask("Organisation name", "My Organisation")

    with factory() as session:
        existing = session.scalar(select(User).where(User.email == email))
        if existing is not None:
            print()
            print(f"An account already exists for {email}.")
            print("Nothing was changed. Use that account to sign in, or pick another email.")
            return 1

        password = _read_password(args.password_stdin)

        user = create_user(
            session,
            email=email,
            full_name=full_name or email.split("@")[0],
            password=password,
            organization_id=None,
        )
        organization = create_organization(
            session,
            name=organization_name,
            slug=_slugify(organization_name),
            owner=user,
        )
        session.commit()

    print()
    print("Done. This is what was created:")
    print(f"  organisation : {organization.name} ({organization.slug})")
    print(f"  owner email  : {user.email}")
    print("  role         : owner (every permission)")
    print()
    print("Sign in at http://127.0.0.1:8000/docs -> POST /api/v1/auth/login")
    print("with that email and the password you just typed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
