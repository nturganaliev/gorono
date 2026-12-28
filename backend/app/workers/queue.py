import logging
from uuid import UUID

from kombu.exceptions import OperationalError

from app.workers.celery_app import celery_app

BULK = "bulk"

logger = logging.getLogger(__name__)


def enqueue_email(delivery_id: UUID, *, bulk: bool = False) -> None:
    """Call after commit. If the broker is down the row stays PENDING and the user can resend.

    Bulk mail has its own queue: a password reset must not wait behind 2,000 reminders.
    """
    try:
        celery_app.send_task("send_email", args=[str(delivery_id)], queue=BULK if bulk else None)
    except OperationalError:
        logger.error("Could not enqueue email delivery %s", delivery_id)
