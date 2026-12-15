"""Reset a local CatalogOps password from the command line.

Usage:
    .venv/bin/python scripts/reset_password.py andrew@example.com

The new password is read with getpass and is never written to shell history.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.auth import AuthError
from services.auth.recovery import reset_local_password
from services.db import init_db, session_scope


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Reset a local CatalogOps user password.",
    )
    parser.add_argument("email", help="Email address of the user to reset")
    args = parser.parse_args(argv)

    password = getpass.getpass("New password: ")
    confirmation = getpass.getpass("Confirm new password: ")
    if password != confirmation:
        print("Passwords do not match.", file=sys.stderr)
        return 1

    init_db()
    try:
        with session_scope() as session:
            user = reset_local_password(
                session,
                email=args.email,
                password=password,
            )
            email = user.email
    except AuthError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(f"Password reset for {email}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
