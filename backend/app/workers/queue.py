import logging
from uuid import UUID

from kombu.exceptions import OperationalError

from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def enqueue_email(delivery_id: UUID) -> None:
    """Call after commit. If the broker is down the row stays PENDING and the user can resend."""
    try:
        celery_app.send_task("send_email", args=[str(delivery_id)])
    except OperationalError:
        logger.error("Could not enqueue email delivery %s", delivery_id)
