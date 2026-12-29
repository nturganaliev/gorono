from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.errors import AppError
from app.models import User
from app.models.enums import SCHOOL_LEADERS, MembershipStatus, Role, UserStatus
from app.services import second_step, sessions

DbSession = Annotated[Session, Depends(get_session)]
_bearer = HTTPBearer(auto_error=False)


def signed_in_user(
    session: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    """Any status. Only for endpoints a user awaiting approval may call."""
    user = sessions.authenticate(session, credentials.credentials) if credentials else None
    if not user:
        raise AppError(401, "unauthorized", "Sign in")
    return user


SignedInUser = Annotated[User, Depends(signed_in_user)]


def approved_user(user: SignedInUser) -> User:
    membership = user.membership
    if (
        user.status != UserStatus.ACTIVE
        or not membership
        or membership.status != MembershipStatus.ACTIVE
    ):
        raise AppError(403, "account_not_active", "The account is not approved")
    if user.must_change_password:
        raise AppError(403, "password_change_required", "Choose your own password first")
    return user


# Only for setting up the second sign-in step.
ApprovedUser = Annotated[User, Depends(approved_user)]


def active_user(user: ApprovedUser, session: DbSession) -> User:
    if second_step.missing(session, user):
        raise AppError(403, "second_step_setup_required", "Set up the second sign-in step")
    return user


ActiveUser = Annotated[User, Depends(active_user)]


def gorono_admin(user: ActiveUser) -> User:
    if not user.membership or user.membership.role != Role.GORONO_ADMIN:
        raise AppError(403, "forbidden", "Not allowed")
    return user


Admin = Annotated[User, Depends(gorono_admin)]


def school_leader(user: ActiveUser) -> User:
    if not user.membership or user.membership.role not in SCHOOL_LEADERS:
        raise AppError(403, "forbidden", "Not allowed")
    return user


SchoolLeader = Annotated[User, Depends(school_leader)]
