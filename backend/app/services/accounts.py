from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import hash_password, hash_token, now, verify_password
from app.models import School, SchoolMembership, User, UserToken
from app.models.enums import EmailTemplate, Locale, MembershipStatus, TokenPurpose, UserStatus
from app.repositories import users
from app.schemas.auth import RegisterInput
from app.schemas.organization import DetailsInput, OwnDetailsInput
from app.services import audit, mail, second_step, sessions
from app.services.sessions import IssuedSession
from app.workers.queue import enqueue_email

BLOCKED = {
    UserStatus.EMAIL_UNVERIFIED: ("email_unverified", "Confirm your email first"),
    UserStatus.REJECTED: ("account_rejected", "The registration was rejected"),
    UserStatus.SUSPENDED: ("account_suspended", "The account is suspended"),
}


def register(session: Session, data: RegisterInput) -> None:
    """Never reveals whether the email is known: the difference is only in the message sent."""
    if data.school_id:
        school = session.get(School, data.school_id)
        if not school or not school.is_active:
            raise AppError(422, "school_unavailable", "Choose another school")
    password_hash = hash_password(data.password)

    user = users.by_email(session, data.email, lock=True)
    if user and user.status != UserStatus.EMAIL_UNVERIFIED:
        delivery = mail.queue(session, user.id, EmailTemplate.ACCOUNT_EXISTS)
        session.commit()
        enqueue_email(delivery)
        return

    if user is None:
        user = User(email=data.email, status=UserStatus.EMAIL_UNVERIFIED)
        session.add(user)
    elif user.membership:
        # Nobody has proved they own this address, so the latest registration wins.
        user.membership.status = MembershipStatus.ENDED
        user.membership.ended_at = now()
    user.password_hash = password_hash
    user.last_name = data.last_name
    user.first_name = data.first_name
    user.middle_name = data.middle_name
    user.preferred_locale = data.locale
    try:
        session.flush()
    except IntegrityError:  # the same email registered at the same moment
        session.rollback()
        return
    session.add(
        SchoolMembership(
            user_id=user.id,
            school_id=data.school_id,
            role=data.role,
            status=MembershipStatus.PENDING,
        )
    )
    audit.record(
        session,
        "user.registered",
        "user",
        user.id,
        actor=None,
        school_id=data.school_id,
        role=data.role,
    )
    delivery = mail.queue(session, user.id, EmailTemplate.VERIFY_EMAIL)
    session.commit()
    enqueue_email(delivery)


def login(session: Session, email: str, password: str, code: str | None = None) -> IssuedSession:
    user = users.by_email(session, email)
    if not verify_password(user.password_hash if user else None, password) or not user:
        raise AppError(401, "invalid_credentials", "Wrong email or password")
    if user.status in BLOCKED:
        raise AppError(403, *BLOCKED[user.status])
    if second_step.is_asked(session, user):
        second_step.check(session, user, code)
    user.first_login_at = user.first_login_at or now()
    return sessions.start(session, user)


def verify_email(session: Session, raw_token: str, password: str) -> IssuedSession:
    """Asks for the password too.

    Otherwise someone could register another person's address, wait for that person to
    click the link, and keep an account whose password only they know.
    """
    user = _user_for_token(session, raw_token, TokenPurpose.VERIFY_EMAIL)
    if user.status != UserStatus.EMAIL_UNVERIFIED:
        raise AppError(400, "invalid_token", "The link is invalid or expired")
    if not verify_password(user.password_hash, password):
        raise AppError(400, "invalid_credentials", "Wrong password")
    user.status = UserStatus.PENDING_APPROVAL
    user.email_verified_at = now()
    spend_tokens(session, user, TokenPurpose.VERIFY_EMAIL)
    audit.record(session, "user.email_verified", "user", user.id, actor=user.id)
    return sessions.start(session, user)


def resend_verification(session: Session, email: str) -> None:
    user = users.by_email(session, email)
    if user and user.status == UserStatus.EMAIL_UNVERIFIED:
        _send(session, user, EmailTemplate.VERIFY_EMAIL)


def forgot_password(session: Session, email: str) -> None:
    user = users.by_email(session, email)
    # An unverified user registers again instead.
    if user and user.status != UserStatus.EMAIL_UNVERIFIED:
        _send(session, user, EmailTemplate.RESET_PASSWORD)


def reset_password(session: Session, raw_token: str, password: str) -> None:
    """Also accepts an invitation: either link proves the person reads this mailbox."""
    purposes = (TokenPurpose.RESET_PASSWORD, TokenPurpose.INVITATION)
    user = _user_for_token(session, raw_token, *purposes)
    user.password_hash = hash_password(password)
    user.must_change_password = False
    user.email_verified_at = user.email_verified_at or now()
    spend_tokens(session, user, *purposes)
    sessions.revoke_all(session, user.id)
    audit.record(session, "user.password_reset", "user", user.id, actor=user.id)
    session.commit()


def set_password(session: Session, email: str, password: str) -> None:
    """From the server's command line. Nobody on the site can help the first administrator."""
    user = users.by_email(session, email, lock=True)
    if not user or user.status != UserStatus.ACTIVE:
        raise AppError(404, "not_found", "No active user with this email")
    user.password_hash = hash_password(password)
    user.must_change_password = False
    spend_tokens(session, user, TokenPurpose.RESET_PASSWORD, TokenPurpose.INVITATION)
    sessions.revoke_all(session, user.id)
    audit.record(session, "user.password_reset", "user", user.id, actor=None)
    session.commit()


def _send(session: Session, user: User, template: EmailTemplate) -> None:
    delivery = mail.queue(session, user.id, template)
    session.commit()
    enqueue_email(delivery)


def change_password(session: Session, user_id: UUID, current: str, password: str) -> IssuedSession:
    """Signs the person out everywhere else: a new password often means the old one leaked."""
    user = users.by_id_locked(session, user_id)
    if not user or not verify_password(user.password_hash, current):
        raise AppError(400, "current_password_wrong", "Wrong current password")
    if password == current:
        raise AppError(422, "password_same", "Choose a password different from the current one")
    user.password_hash = hash_password(password)
    user.must_change_password = False
    spend_tokens(session, user, TokenPurpose.RESET_PASSWORD, TokenPurpose.INVITATION)
    sessions.revoke_all(session, user.id)
    audit.record(session, "user.password_changed", "user", user.id, actor=user.id)
    return sessions.start(session, user)


def set_language(session: Session, user: User, locale: Locale) -> User:
    user.preferred_locale = locale
    session.commit()
    return user


def correct_own_details(session: Session, user_id: UUID, data: OwnDetailsInput) -> User:
    """The name and email. The school and position stay with Gorono.

    A new email takes the password, or an unlocked computer would be enough to take the
    account away.
    """
    user = users.by_id_locked(session, user_id)
    if not user:
        raise AppError(404, "not_found", "User not found")
    changed = changed_details(user, data)
    if "email" in changed and not verify_password(user.password_hash, data.current_password or ""):
        raise AppError(400, "current_password_wrong", "Wrong current password")
    if not changed:
        return user
    rewrite_details(session, user, data, changed)
    delivery = (
        mail.queue(session, user.id, EmailTemplate.EMAIL_CHANGED) if "email" in changed else None
    )
    audit.record(session, "user.details_changed", "user", user.id, actor=user.id, fields=changed)
    session.commit()
    if delivery:
        enqueue_email(delivery)
    return user


def changed_details(user: User, data: DetailsInput) -> list[str]:
    return [
        name for name in DetailsInput.model_fields if getattr(user, name) != getattr(data, name)
    ]


def rewrite_details(
    session: Session, user: User, data: DetailsInput, changed: Sequence[str]
) -> None:
    if "email" in changed:
        spend_tokens(session, user, *TokenPurpose)  # they went to the old address
    for name in changed:
        setattr(user, name, getattr(data, name))
    try:
        session.flush()
    except IntegrityError as exc:
        raise AppError(409, "email_taken", "This email is already registered") from exc


def _user_for_token(session: Session, raw_token: str, *purposes: TokenPurpose) -> User:
    user_id = session.scalar(
        select(UserToken.user_id)
        .where(
            UserToken.token_hash == hash_token(raw_token),
            UserToken.purpose.in_(purposes),
            UserToken.used_at.is_(None),
            UserToken.expires_at > now(),
        )
        .with_for_update()
    )
    user = users.by_id_locked(session, user_id) if user_id else None
    if not user:
        raise AppError(400, "invalid_token", "The link is invalid or expired")
    return user


def spend_tokens(session: Session, user: User, *purposes: TokenPurpose) -> None:
    """Links already sent stop working."""
    session.execute(
        update(UserToken)
        .where(
            UserToken.user_id == user.id,
            UserToken.purpose.in_(purposes),
            UserToken.used_at.is_(None),
        )
        .values(used_at=now())
    )
