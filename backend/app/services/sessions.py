from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import create_access_token, hash_token, new_token, now, read_access_token
from app.models import AuthSession, RefreshToken, User
from app.services import audit

# Two tabs, or a reload that loses the response, may present the same token twice.
REUSE_GRACE = timedelta(seconds=10)


@dataclass(frozen=True)
class IssuedSession:
    user: User
    access_token: str
    refresh_token: str


def _issue(session: Session, auth: AuthSession, user: User) -> IssuedSession:
    raw, digest = new_token()
    session.add(RefreshToken(session_id=auth.id, token_hash=digest))
    session.commit()
    return IssuedSession(user, create_access_token(auth.id), raw)


def start(session: Session, user: User) -> IssuedSession:
    expires = now() + timedelta(days=get_settings().refresh_token_days)
    auth = AuthSession(user_id=user.id, expires_at=expires)
    session.add(auth)
    session.flush()
    return _issue(session, auth, user)


def refresh(session: Session, raw: str | None) -> IssuedSession:
    denied = AppError(401, "unauthorized", "Sign in again")
    token = session.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(raw or ""))
        .with_for_update()
    )
    auth = session.get(AuthSession, token.session_id) if token else None
    if not token or not auth or auth.revoked_at or auth.expires_at <= now():
        raise denied
    if token.used_at and now() - token.used_at > REUSE_GRACE:
        # A rotated token came back: assume it was stolen and end the whole login.
        auth.revoked_at = now()
        audit.record(session, "auth.refresh_reuse", "user", auth.user_id, actor=None)
        session.commit()
        raise denied
    token.used_at = token.used_at or now()
    return _issue(session, auth, session.get_one(User, auth.user_id))


def end(session: Session, raw: str | None) -> None:
    token = session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw or ""))
    )
    if token:
        auth = session.get_one(AuthSession, token.session_id)
        auth.revoked_at = auth.revoked_at or now()
        session.commit()


def revoke_all(session: Session, user_id: UUID) -> None:
    session.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now())
    )


def authenticate(session: Session, access_token: str) -> User | None:
    """Checks the login on every request, so logout and suspension act at once."""
    session_id = read_access_token(access_token)
    if not session_id:
        return None
    return session.scalar(
        select(User)
        .join(AuthSession, AuthSession.user_id == User.id)
        .where(
            AuthSession.id == session_id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now(),
        )
    )
