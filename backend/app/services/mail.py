import smtplib
import ssl
from collections.abc import Callable
from datetime import timedelta
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import new_token, now
from app.models import (
    AssignmentRecipient,
    EmailDelivery,
    SiteText,
    SurveyAssignment,
    User,
    UserToken,
)
from app.models.enums import (
    AssignmentStatus,
    EmailStatus,
    EmailTemplate,
    Locale,
    TokenPurpose,
    UserStatus,
)

# Marks the texts of letters among the texts administrators may change.
PREFIX = "Mail."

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
    EmailTemplate.INVITATION: {
        Locale.ru: (
            "Приглашение — Платформа Гороно",
            "Здравствуйте!\n\nГороно создал для вас аккаунт на платформе опросов. Чтобы начать, "
            "откройте ссылку и придумайте пароль:\n{link}\n\nСсылка действует {days} дн. "
            "Если она устарела, нажмите «Забыли пароль?» на странице входа. "
            "Если вы не работаете в школе, ничего делать не нужно.",
        ),
        Locale.ky: (
            "Чакыруу — Гороно платформасы",
            "Саламатсызбы!\n\nГороно сизге сурамжылоо платформасында аккаунт ачты. Баштоо үчүн "
            "шилтемени ачып, сырсөз ойлоп табыңыз:\n{link}\n\nШилтеме {days} күн жарактуу. "
            "Эгер эскирсе, кирүү барагында «Сырсөздү унуттуңузбу?» дегенди басыңыз. "
            "Эгер мектепте иштебесеңиз, эч нерсе кылуунун кереги жок.",
        ),
    },
    EmailTemplate.RESET_BY_ADMIN: {
        Locale.ru: (
            "Новый пароль — Платформа Гороно",
            "Здравствуйте!\n\nАдминистратор Гороно отправил вам ссылку, чтобы вы задали новый "
            "пароль:\n{link}\n\nСсылка действует {reset_hours} ч. Пока вы не зададите новый "
            "пароль, работает прежний.",
        ),
        Locale.ky: (
            "Жаңы сырсөз — Гороно платформасы",
            "Саламатсызбы!\n\nГоронунун администратору жаңы сырсөз коюшуңуз үчүн шилтеме "
            "жөнөттү:\n{link}\n\nШилтеме {reset_hours} саат жарактуу. Жаңы сырсөз "
            "койгонго чейин мурункусу иштей берет.",
        ),
    },
    EmailTemplate.EMAIL_CHANGED: {
        Locale.ru: (
            "Новый email для входа — Платформа Гороно",
            "Здравствуйте!\n\nАдминистратор Гороно исправил email вашего аккаунта на "
            "платформе опросов. Теперь входите с этим адресом, пароль прежний:\n{link}\n\n"
            "Если вы не работаете в школе, ничего делать не нужно.",
        ),
        Locale.ky: (
            "Кирүү үчүн жаңы email — Гороно платформасы",
            "Саламатсызбы!\n\nГоронунун администратору сурамжылоо платформасындагы "
            "аккаунтуңуздун email дарегин оңдоду. Эми ушул дарек менен кириңиз, сырсөз "
            "мурункудай:\n{link}\n\nЭгер мектепте иштебесеңиз, эч нерсе кылуунун кереги жок.",
        ),
    },
    EmailTemplate.SURVEY_ASSIGNED: {
        Locale.ru: (
            "Новый опрос — Платформа Гороно",
            "Здравствуйте!\n\nВам назначен опрос «{title}».{due}\n\nОткрыть опрос:\n{link}",
        ),
        Locale.ky: (
            "Жаңы сурамжылоо — Гороно платформасы",
            "Саламатсызбы!\n\nСизге «{title}» сурамжылоосу дайындалды.{due}\n\n"
            "Сурамжылоону ачуу:\n{link}",
        ),
    },
    EmailTemplate.SURVEY_REMINDER: {
        Locale.ru: (
            "Напоминание об опросе — Платформа Гороно",
            "Здравствуйте!\n\nВы ещё не ответили на опрос «{title}».{due}\n\n"
            "Открыть опрос:\n{link}",
        ),
        Locale.ky: (
            "Сурамжылоо жөнүндө эскертүү — Гороно платформасы",
            "Саламатсызбы!\n\nСиз «{title}» сурамжылоосуна азырынча жооп бере элексиз.{due}\n\n"
            "Сурамжылоону ачуу:\n{link}",
        ),
    },
}

DUE = {Locale.ru: " Ответить можно до {due}.", Locale.ky: " Жооп берүү мөөнөтү: {due}."}

DONE = (EmailStatus.SENT, EmailStatus.REFUSED)


class MailError(Exception):
    """Holds only the kind of failure: servers repeat the address in their replies."""


Sender = Callable[[EmailMessage], None]


def queue(
    session: Session, user_id: UUID, template: EmailTemplate, assignment_id: UUID | None = None
) -> UUID:
    delivery = EmailDelivery(user_id=user_id, template=template, assignment_id=assignment_id)
    session.add(delivery)
    session.flush()
    return delivery.id


def send_smtp(message: EmailMessage) -> None:
    settings = get_settings()
    message["From"] = settings.smtp_from
    # Mail without these two looks like spam.
    message["Date"] = format_datetime(now())
    message["Message-ID"] = make_msgid(domain=settings.smtp_from.rpartition("@")[2])
    tls = ssl.create_default_context()
    smtp: smtplib.SMTP
    if settings.smtp_port == 465:
        smtp = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15, context=tls)
    else:
        smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
    with smtp:
        if settings.smtp_use_tls and settings.smtp_port != 465:
            smtp.starttls(context=tls)
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        smtp.send_message(message)


def deliver(session: Session, delivery_id: UUID, send: Sender = send_smtp) -> None:
    """Send once. The token is created here, so a raw token never reaches the queue."""
    delivery = session.scalar(
        select(EmailDelivery).where(EmailDelivery.id == delivery_id).with_for_update()
    )
    if not delivery or delivery.status in DONE:
        return
    user = session.get_one(User, delivery.user_id)
    delivery.attempts += 1
    if delivery.assignment_id:
        message = _compose_survey(session, user, delivery.template, delivery.assignment_id)
    else:
        message = _compose(session, user, delivery.template)
    if message:
        try:
            send(message)
        except OSError as error:  # includes SMTPException
            session.rollback()  # drops the unsent token
            failed = session.get_one(EmailDelivery, delivery_id)
            failed.attempts += 1
            refused = isinstance(error, smtplib.SMTPRecipientsRefused) and all(
                code >= 500 for code, _ in error.recipients.values()
            )
            failed.status = EmailStatus.REFUSED if refused else EmailStatus.FAILED
            session.commit()
            if refused:
                return
            raise MailError(type(error).__name__) from None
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
    elif template == EmailTemplate.RESET_BY_ADMIN:
        if user.status != UserStatus.ACTIVE:
            return None  # suspended while the message was waiting
        ttl = timedelta(hours=settings.admin_reset_ttl_hours)
        link = f"{base}/reset-password#{_token(session, user, TokenPurpose.RESET_PASSWORD, ttl)}"
    elif template == EmailTemplate.INVITATION:
        if not user.is_invited:
            return None  # accepted or suspended while the message was waiting
        ttl = timedelta(days=settings.invitation_ttl_days)
        link = f"{base}/reset-password#{_token(session, user, TokenPurpose.INVITATION, ttl)}"
    else:
        link = f"{base}/login"

    return _message(
        session,
        user,
        template,
        link=link,
        hours=settings.email_verification_ttl_hours,
        minutes=settings.password_reset_ttl_minutes,
        days=settings.invitation_ttl_days,
        reset_hours=settings.admin_reset_ttl_hours,
    )


def _compose_survey(
    session: Session, user: User, template: EmailTemplate, assignment_id: UUID
) -> EmailMessage | None:
    assignment = session.get_one(SurveyAssignment, assignment_id)
    recipient = session.get_one(AssignmentRecipient, (assignment_id, user.id))
    moment = now()
    if (
        recipient.attempts_used
        or user.status != UserStatus.ACTIVE
        or assignment.status != AssignmentStatus.ACTIVE
        or (assignment.due_at and assignment.due_at <= moment)
    ):
        return None  # answered or closed while the message was waiting
    settings, locale = get_settings(), user.preferred_locale
    title = assignment.version.content["title"]
    due = ""
    if assignment.due_at:
        local = assignment.due_at.astimezone(ZoneInfo(settings.timezone))
        due = " " + _text(session, f"{PREFIX}due", locale).format(due=f"{local:%d.%m.%Y, %H:%M}")
    return _message(
        session,
        user,
        template,
        link=f"{settings.app_base_url}/{locale.value}/assignments/{assignment_id}",
        title=title[locale.value] or title["ru"] or title["ky"],
        due=due,
    )


def originals(locale: Locale) -> dict[str, str]:
    """What the letters say until an administrator changes it, by the key of the text."""
    found = {f"{PREFIX}due": DUE[locale].strip()}
    for template, texts in TEXTS.items():
        subject, body = texts[locale]
        found |= {f"{PREFIX}{template}.subject": subject, f"{PREFIX}{template}.body": body}
    return found


def _text(session: Session, key: str, locale: Locale) -> str:
    changed = session.get(SiteText, (key, locale))
    return changed.text if changed else originals(locale)[key]


def _message(
    session: Session, user: User, template: EmailTemplate, **values: object
) -> EmailMessage:
    locale, key = user.preferred_locale, f"{PREFIX}{template}"
    message = EmailMessage()
    message["Subject"] = _text(session, f"{key}.subject", locale)
    message["To"] = user.email
    message.set_content(_text(session, f"{key}.body", locale).format(**values))
    return message


def _token(session: Session, user: User, purpose: TokenPurpose, ttl: timedelta) -> str:
    # Goes into the URL fragment, which browsers never send to servers or in Referer.
    raw, digest = new_token()
    session.add(
        UserToken(user_id=user.id, purpose=purpose, token_hash=digest, expires_at=now() + ttl)
    )
    return raw
