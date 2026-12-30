"""Commands for whoever runs the server.

python -m app.cli create-admin: make the first Gorono administrator.
python -m app.cli grant-answers: let an administrator see individual answers.
python -m app.cli reset-second-step: for an administrator who lost the phone and the codes.
python -m app.cli set-password: for an administrator who cannot sign in or get a link.
python -m app.cli load-schools < FILE: add the schools of Naryn oblast from an Excel file.
python -m app.cli status: say what needs attention; fails if anything does.
"""

import argparse
import sys
from getpass import getpass

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core.database import get_engine
from app.core.errors import AppError
from app.schemas.common import Email, Name, NewPassword
from app.services import accounts, school_import, second_step
from app.services.administration import bootstrap_admin, restore_answers_access
from app.services.monitor import problems


class PasswordInput(BaseModel):
    password: NewPassword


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
    commands = parser.add_subparsers(required=True, dest="command")
    create = commands.add_parser("create-admin")
    create.add_argument("--email", required=True)
    create.add_argument("--last-name", required=True)
    create.add_argument("--first-name", required=True)
    commands.add_parser("grant-answers").add_argument("--email", required=True)
    commands.add_parser("reset-second-step").add_argument("--email", required=True)
    commands.add_parser("set-password").add_argument("--email", required=True)
    commands.add_parser("load-schools")
    commands.add_parser("status")
    args = parser.parse_args()
    if args.command == "status":
        with Session(get_engine()) as session:
            found = problems(session)
        if found:
            sys.exit("\n".join(found))
        print("Everything is fine")
        return
    try:
        if args.command == "grant-answers":
            with Session(get_engine()) as session:
                restore_answers_access(session, args.email.lower())
            print("Access granted")
            return
        if args.command == "load-schools":
            with Session(get_engine()) as session:
                loaded = school_import.load(session, sys.stdin.buffer.read())
            print(f"Added: {loaded.added}. Already here: {loaded.known}")
            for village in loaded.unknown_villages:
                print(f"Village not in the list, only the district is set: {village}")
            return
        if args.command == "reset-second-step":
            with Session(get_engine()) as session:
                second_step.reset(session, args.email.lower())
            print("Done: they will set it up again at the next sign-in")
            return
        if args.command == "set-password":
            password = PasswordInput(password=read_password()).password
            with Session(get_engine()) as session:
                accounts.set_password(session, args.email.lower(), password)
            print("Password set")
            return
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
