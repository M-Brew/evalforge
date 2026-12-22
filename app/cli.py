"""
Administrative commands.

    python -m app.cli create-user --email you@example.com
    python -m app.cli transfer-projects \\
        --from legacy-owner@evalforge.invalid --to you@example.com

create-user prompts for the password, so it is not left in the
shell history.
"""

import argparse
import getpass
import sys

from app.core.exceptions import ApplicationError
from app.schemas.auth import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH


def _create_user(args: argparse.Namespace) -> int:
    from app.db.session import SessionLocal
    from app.services.user_service import create_user

    password = getpass.getpass("Password: ")

    if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        print(
            f"The password must have {PASSWORD_MIN_LENGTH} to "
            f"{PASSWORD_MAX_LENGTH} characters.",
            file=sys.stderr,
        )
        return 1

    if getpass.getpass("Repeat password: ") != password:
        print("The passwords do not match.", file=sys.stderr)
        return 1

    with SessionLocal() as db:
        user = create_user(db, email=args.email, password=password)

    print(f"Created user {user.email} ({user.id}).")
    return 0


def _transfer_projects(args: argparse.Namespace) -> int:
    from app.db.session import SessionLocal
    from app.services.user_service import transfer_projects

    with SessionLocal() as db:
        moved = transfer_projects(
            db,
            from_email=args.from_email,
            to_email=args.to_email,
        )

    print(f"Transferred {moved} project(s) to {args.to_email}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser("create-user", help="Create a user.")
    create.add_argument("--email", required=True)
    create.set_defaults(handler=_create_user)

    transfer = commands.add_parser(
        "transfer-projects",
        help="Give all of one user's projects to another user.",
    )
    transfer.add_argument("--from", dest="from_email", required=True)
    transfer.add_argument("--to", dest="to_email", required=True)
    transfer.set_defaults(handler=_transfer_projects)

    args = parser.parse_args(argv)

    try:
        return args.handler(args)

    except ApplicationError as exc:
        print(exc.message, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
