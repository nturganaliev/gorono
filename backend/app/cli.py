"""python -m app.cli create-admin: make the first Gorono administrator."""

import argparse
import sys
from getpass import getpass

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core.database import get_engine
from app.core.errors import AppError
from app.schemas.common import Email, Name, NewPassword
from app.services.administration import bootstrap_admin


class AdminInput(BaseModel):
    email: Email
    password: NewPassword
    last_name: Name
    first_name: Name


def read_password() -> str:
    """Never a command-line argument: those stay in shell history."""
    if not sys.stdin.isatty():
        return sys.stdin.readline().rstrip("\r\n")
    password = getpass("Password (10+ characters): ")
    if getpass("Repeat password: ") != password:
        sys.exit("Passwords do not match")
    return password


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    create = parser.add_subparsers(required=True).add_parser("create-admin")
    create.add_argument("--email", required=True)
    create.add_argument("--last-name", required=True)
    create.add_argument("--first-name", required=True)
    args = parser.parse_args()
    try:
        data = AdminInput(
            email=args.email,
            last_name=args.last_name,
            first_name=args.first_name,
            password=read_password(),
        )
        with Session(get_engine()) as session:
            bootstrap_admin(session, **data.model_dump())
    except ValidationError as exc:
        # Not str(exc): it prints the rejected password.
        sys.exit("\n".join(f"{e['loc'][0]}: {e['msg']}" for e in exc.errors()))
    except AppError as exc:
        sys.exit(exc.message)
    print("Administrator created")


if __name__ == "__main__":
    main()
