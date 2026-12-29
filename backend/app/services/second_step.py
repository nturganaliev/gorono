"""The second sign-in step: a code from a phone app.

Asked of administrators, unless one of them has turned it off for the site, and of every
person for whom it is on.
"""

import base64
import secrets
from uuid import UUID

import segno
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core import totp
from app.core.errors import AppError
from app.core.rate_limit import Limit, enforce
from app.core.security import hash_token, now
from app.models import RecoveryCode, SchoolMembership, SiteSettings, User
from app.models.enums import MembershipStatus, Role, UserStatus
from app.repositories import users
from app.schemas.auth import SecondStepSetup, SignedInUserOut
from app.services import audit, sessions
from app.services.sessions import IssuedSession

RECOVERY_CODES = 8


def _limit(user_id: UUID) -> None:
    # Checked only after the password, so a stranger cannot use it to lock anyone out.
    # The daily limit is what makes slow guessing with a stolen password hopeless.
    enforce(
        Limit("second-step", str(user_id), 10),
        Limit("second-step-day", str(user_id), 30, 86400),
    )


def _clean(code: str) -> str:
    return code.replace(" ", "").replace("-", "").upper()


def is_required(session: Session) -> bool:
    settings = session.get(SiteSettings, 1)
    return settings is None or settings.second_step_required


def is_locked(session: Session, user: User) -> bool:
    """The setting of the site decides, not the person."""
    is_admin = user.membership is not None and user.membership.role == Role.GORONO_ADMIN
    return is_admin and is_required(session)


def is_asked(session: Session, user: User) -> bool:
    return user.second_step_on or is_locked(session, user)


def missing(session: Session, user: User) -> bool:
    """Somebody who has to connect a phone before doing anything else."""
    return not user.mfa_enabled and user.status == UserStatus.ACTIVE and is_asked(session, user)


def describe(session: Session, user: User) -> SignedInUserOut:
    out = SignedInUserOut.model_validate(user)
    out.asks_second_step = is_asked(session, user)
    out.needs_second_step = missing(session, user)
    out.second_step_locked = is_locked(session, user)
    return out


def set_required(session: Session, actor: User, required: bool, code: str | None) -> None:
    """For all administrators at once. Turning it off takes a code: a password is not enough."""
    if required == is_required(session):
        return
    if required:
        # The others may have come in with the password alone.
        others = select(SchoolMembership.user_id).where(
            SchoolMembership.role == Role.GORONO_ADMIN,
            SchoolMembership.status == MembershipStatus.ACTIVE,
            SchoolMembership.user_id != actor.id,
        )
        for user_id in session.scalars(others).all():
            sessions.revoke_all(session, user_id)
    else:
        check(session, actor, code)
    session.merge(SiteSettings(id=1, second_step_required=required))
    action = "user.second_step_required" if required else "user.second_step_optional"
    audit.record(session, action, "user", actor.id, actor=actor.id)
    session.commit()


def check(session: Session, user: User, code: str | None) -> None:
    """Every code works once. The caller commits."""
    if not user.mfa_secret:
        return
    if not code:
        raise AppError(401, "second_step_required", "Enter the code from the app")
    _limit(user.id)
    code = _clean(code)
    step = totp.matching_step(user.mfa_secret, code, now().timestamp())
    # In one statement each, so two requests cannot both spend the same code.
    if step is not None:
        spent = session.scalar(
            update(User)
            .where(User.id == user.id, User.mfa_last_step < step)
            .values(mfa_last_step=step)
            .returning(User.id)
        )
    else:
        spent = session.scalar(
            update(RecoveryCode)
            .where(
                RecoveryCode.user_id == user.id,
                # The codes have no 0 or 1, but handwriting does.
                RecoveryCode.code_hash == hash_token(code.replace("0", "O").replace("1", "I")),
                RecoveryCode.used_at.is_(None),
            )
            .values(used_at=now())
            .returning(RecoveryCode.id)
        )
        if spent:
            audit.record(session, "auth.recovery_code_used", "user", user.id, actor=user.id)
    if not spent:
        raise AppError(401, "second_step_invalid", "Wrong or used code")


def set_up(session: Session, user: User, code: str | None) -> SecondStepSetup:
    """A new secret, not in force until `confirm`. Replacing a phone needs a current code."""
    check(session, user, code)
    secret = totp.new_secret()
    user.mfa_pending_secret = secret
    session.commit()
    image = segno.make(totp.app_link(secret, user.email), error="m")
    return SecondStepSetup(secret=secret, image=image.svg_data_uri(scale=5, border=4, light="#fff"))


def confirm(session: Session, user: User, code: str) -> tuple[IssuedSession, list[str]]:
    secret = user.mfa_pending_secret
    step = totp.matching_step(secret, _clean(code), now().timestamp()) if secret else None
    if step is None:
        raise AppError(422, "second_step_invalid", "Wrong or used code")
    user.mfa_secret, user.mfa_pending_secret, user.mfa_last_step = secret, None, step
    if not is_asked(session, user):
        user.second_step_on = True  # their own choice
    codes = [base64.b32encode(secrets.token_bytes(10)).decode()[:12] for _ in range(RECOVERY_CODES)]
    session.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
    session.add_all(RecoveryCode(user_id=user.id, code_hash=hash_token(code)) for code in codes)
    audit.record(session, "user.second_step_enabled", "user", user.id, actor=user.id)
    # Logins made with the password alone end here.
    sessions.revoke_all(session, user.id)
    issued = sessions.start(session, user)
    return issued, ["-".join((code[:4], code[4:8], code[8:])) for code in codes]


def turn_off(session: Session, user: User, code: str | None) -> User:
    """By the person. The code proves that it is not somebody at an open computer."""
    if is_locked(session, user):
        raise AppError(409, "second_step_locked", "Administrators must use the second step")
    if user.second_step_on:
        check(session, user, code)
        forget(session, user)
        audit.record(session, "user.second_step_disabled", "user", user.id, actor=user.id)
        session.commit()
    return user


def forget(session: Session, user: User) -> None:
    """The phone and its codes stop counting. The caller commits."""
    user.second_step_on = False
    user.mfa_secret = user.mfa_pending_secret = None
    session.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))


def reset(session: Session, email: str) -> None:
    """From the server's command line, for whoever lost both the phone and the codes."""
    user = users.by_email(session, email, lock=True)
    if not user or not user.mfa_secret:
        raise AppError(404, "not_found", "No user with this email has a second step")
    user.mfa_secret = user.mfa_pending_secret = None
    session.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
    sessions.revoke_all(session, user.id)
    audit.record(session, "user.second_step_reset", "user", user.id, actor=None)
    session.commit()
