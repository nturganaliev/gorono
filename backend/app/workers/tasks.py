import smtplib
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.database import get_engine
from app.services import mail
from app.workers.celery_app import celery_app


@celery_app.task(  # type: ignore[untyped-decorator]
    name="send_email",
    autoretry_for=(smtplib.SMTPException, OSError),
    retry_backoff=30,
    max_retries=5,
)
def send_email(delivery_id: str) -> None:
    with Session(get_engine()) as session:
        mail.deliver(session, UUID(delivery_id))
