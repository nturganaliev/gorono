import smtplib
import ssl
from collections.abc import Callable
from datetime import timedelta
from email.message import EmailMessage
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import new_token, now
from app.models import EmailDelivery, User, UserToken
from app.models.enums import EmailStatus, EmailTemplate, Locale, TokenPurpose, UserStatus

TEXTS: dict[EmailTemplate, dict[Locale, tuple[str, str]]] = {
    EmailTemplate.VERIFY_EMAIL: {
        Locale.ru: (
            "Подтвердите email — Платформа Гороно",
            "Здравствуйте!\n\nЧтобы подтвердить email, откройте ссылку и введите пароль, "
            "указанный при регистрации:\n{link}\n\nСсылка действует {hours} ч. "
            "Если вы не регистрировались, не открывайте её.",
        ),
        Locale.ky: (
            "Email дарегиңизди ырастаңыз — Гороно платформасы",
            "Саламатсызбы!\n\nEmail дарегиңизди ырастоо үчүн шилтемени ачып, катталууда "
            "көрсөткөн сырсөзүңүздү жазыңыз:\n{link}\n\nШилтеме {hours} саат жарактуу. "
            "Эгер сиз катталбасаңыз, аны ачпаңыз.",
        ),
    },
    EmailTemplate.ACCOUNT_EXISTS: {
        Locale.ru: (
            "У вас уже есть аккаунт — Платформа Гороно",
            "Здравствуйте!\n\nКто-то пытался зарегистрироваться с этим email, но аккаунт уже "
            "существует. Войти или восстановить пароль можно здесь:\n{link}\n\n"
            "Если это были не вы, ничего делать не нужно.",
        ),
        Locale.ky: (
            "Сиздин аккаунтуңуз бар — Гороно платформасы",
            "Саламатсызбы!\n\nБул email менен катталууга аракет болду, бирок аккаунт мурунтан "
            "эле бар. Кирүү же сырсөздү калыбына келтирүү:\n{link}\n\n"
            "Эгер бул сиз эмес болсоңуз, эч нерсе кылуунун кереги жок.",
        ),
    },
    EmailTemplate.RESET_PASSWORD: {
        Locale.ru: (
            "Восстановление пароля — Платформа Гороно",
            "Здравствуйте!\n\nЧтобы задать новый пароль, откройте ссылку:\n{link}\n\n"
            "Ссылка действует {minutes} мин. Если вы не запрашивали её, "
            "ничего делать не нужно.",
        ),
        Locale.ky: (
            "Сырсөздү калыбына келтирүү — Гороно платформасы",
            "Саламатсызбы!\n\nЖаңы сырсөз коюу үчүн шилтемени ачыңыз:\n{link}\n\n"
            "Шилтеме {minutes} мүнөт жарактуу. Эгер сиз сурабасаңыз, "
            "эч нерсе кылуунун кереги жок.",
        ),
    },
}

Sender = Callable[[EmailMessage], None]


def queue(session: Session, user: User, template: EmailTemplate) -> UUID:
    delivery = EmailDelivery(user_id=user.id, template=template)
    session.add(delivery)
    session.flush()
    return delivery.id


def send_smtp(message: EmailMessage) -> None:
    settings = get_settings()
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        if settings.smtp_use_tls:
            smtp.starttls(context=ssl.create_default_context())
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        smtp.send_message(message)


def deliver(session: Session, delivery_id: UUID, send: Sender = send_smtp) -> None:
    """Send once. The token is created here, so a raw token never reaches the queue."""
    delivery = session.scalar(
        select(EmailDelivery).where(EmailDelivery.id == delivery_id).with_for_update()
    )
    if not delivery or delivery.status == EmailStatus.SENT:
        return
    user = session.get_one(User, delivery.user_id)
    delivery.attempts += 1
    message = _compose(session, user, delivery.template)
    if message:
        try:
            send(message)
        except (smtplib.SMTPException, OSError):
            session.rollback()  # drops the unsent token
            failed = session.get_one(EmailDelivery, delivery_id)
            failed.attempts += 1
            failed.status = EmailStatus.FAILED
            session.commit()
            raise
    delivery.status = EmailStatus.SENT
    delivery.sent_at = now()
    session.commit()


def _compose(session: Session, user: User, template: EmailTemplate) -> EmailMessage | None:
    settings = get_settings()
    base = f"{settings.app_base_url}/{user.preferred_locale.value}"
    if template == EmailTemplate.VERIFY_EMAIL:
        if user.status != UserStatus.EMAIL_UNVERIFIED:
            return None  # verified while the message was waiting
        ttl = timedelta(hours=settings.email_verification_ttl_hours)
        link = f"{base}/verify-email#{_token(session, user, TokenPurpose.VERIFY_EMAIL, ttl)}"
    elif template == EmailTemplate.RESET_PASSWORD:
        ttl = timedelta(minutes=settings.password_reset_ttl_minutes)
        link = f"{base}/reset-password#{_token(session, user, TokenPurpose.RESET_PASSWORD, ttl)}"
    else:
        link = f"{base}/login"

    subject, body = TEXTS[template][user.preferred_locale]
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from
    message["To"] = user.email
    message.set_content(
        body.format(
            link=link,
            hours=settings.email_verification_ttl_hours,
            minutes=settings.password_reset_ttl_minutes,
        )
    )
    return message


def _token(session: Session, user: User, purpose: TokenPurpose, ttl: timedelta) -> str:
    # Goes into the URL fragment, which browsers never send to servers or in Referer.
    raw, digest = new_token()
    session.add(
        UserToken(user_id=user.id, purpose=purpose, token_hash=digest, expires_at=now() + ttl)
    )
    return raw
