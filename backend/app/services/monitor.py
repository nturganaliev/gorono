"""Notices what nobody would see until it hurt: unsent email, old backups, a full disk."""

import logging
import shutil
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from urllib.request import urlopen
from uuid import UUID

from sqlalchemy import ColumnElement, delete, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import get_redis
from app.core.security import now
from app.models import AuthSession, EmailDelivery, RefreshToken, UserToken
from app.services import mail

logger = logging.getLogger("app.monitor")

# The queue's own retries have ended by then.
STUCK_AFTER = timedelta(hours=1)
# Older than this, a message is no longer worth sending.
GIVE_UP_AFTER = timedelta(days=1)
BACKUP_MAX_AGE = timedelta(hours=26)
DISK_LIMIT = 0.9
KEEP_EXPIRED = timedelta(days=7)
ALERT_EVERY = timedelta(days=1)


def _unsent() -> ColumnElement[bool]:
    return EmailDelivery.status.not_in(mail.DONE)


def stuck_emails(session: Session) -> list[UUID]:
    """Worth another try: the broker lost them, or the mail server was down for long."""
    moment = now()
    query = select(EmailDelivery.id).where(
        _unsent(),
        EmailDelivery.created_at < moment - STUCK_AFTER,
        EmailDelivery.created_at > moment - GIVE_UP_AFTER,
    )
    return list(session.scalars(query.order_by(EmailDelivery.created_at)))


def purge_expired_logins(session: Session) -> None:
    """Sessions and one-time tokens only. They are not history: the audit log is."""
    limit = now() - KEEP_EXPIRED
    ended = select(AuthSession.id).where(
        or_(AuthSession.expires_at < limit, AuthSession.revoked_at < limit)
    )
    session.execute(delete(RefreshToken).where(RefreshToken.session_id.in_(ended)))
    session.execute(delete(AuthSession).where(AuthSession.id.in_(ended)))
    session.execute(delete(UserToken).where(UserToken.expires_at < limit))
    session.commit()


def _backup_problems(folder: Path) -> list[str]:
    found = []
    try:
        written = datetime.fromtimestamp((folder / "last-success").stat().st_mtime, UTC)
        if now() - written > BACKUP_MAX_AGE:
            found.append(f"The last good backup is from {written:%Y-%m-%d %H:%M} UTC")
    except FileNotFoundError:
        found.append("There is no good backup yet")
    disk = shutil.disk_usage(folder)
    if disk.used / disk.total > DISK_LIMIT:
        found.append(f"The disk is {disk.used / disk.total:.0%} full")
    return found


def problems(session: Session) -> list[str]:
    settings = get_settings()
    found = []
    unsent = session.scalar(
        select(func.count()).where(
            _unsent(),
            EmailDelivery.created_at < now() - STUCK_AFTER,
            EmailDelivery.created_at > now() - 2 * GIVE_UP_AFTER,
        )
    )
    if unsent:
        found.append(f"Emails that could not be sent: {unsent}")
    if settings.backup_dir:
        found += _backup_problems(Path(settings.backup_dir))
    return found


def watch(session: Session, send: mail.Sender = mail.send_smtp) -> list[str]:
    """Reports good health to an outside service, and problems by email once a day.

    The outside service is what notices that this server, or its email, is gone altogether.
    """
    settings = get_settings()
    found = problems(session)
    alerted = f"alerted:{settings.app_env}"
    if not found:
        get_redis().delete(alerted)
        if settings.heartbeat_url:
            with urlopen(settings.heartbeat_url, timeout=10):  # noqa: S310 - https, checked
                pass
        return []
    logger.error("Problems: %s", "; ".join(found))
    if settings.alert_email and get_redis().set(alerted, 1, ex=ALERT_EVERY, nx=True):
        message = EmailMessage()
        message["Subject"] = "Gorono platform needs attention"
        message["To"] = settings.alert_email
        message.set_content("\n".join(found) + "\n\nWhat to do: docs/runbook.md\n")
        try:
            send(message)
        except OSError:  # includes SMTPException
            get_redis().delete(alerted)
            raise mail.MailError("The alert could not be sent") from None
    return found
