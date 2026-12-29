"""The words of the site and its letters, as administrators changed them (ADR 0013).

The original texts of the pages live in the frontend, which also checks a changed one before
showing it. Here only the letters can be checked.
"""

from string import Formatter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import SiteText, User
from app.models.enums import Locale
from app.schemas.texts import TextInput, Texts, TextsOut
from app.services import audit, mail


def changed(session: Session, locale: Locale) -> dict[str, str]:
    """For the pages. Letters are not public."""
    rows = session.scalars(select(SiteText).where(SiteText.locale == locale))
    return {row.key: row.text for row in rows if not row.key.startswith(mail.PREFIX)}


def everything(session: Session) -> TextsOut:
    found: Texts = {locale: {} for locale in Locale}
    for row in session.scalars(select(SiteText)):
        found[row.locale][row.key] = row.text
    return TextsOut(changed=found, letters={locale: mail.originals(locale) for locale in Locale})


def change(session: Session, actor: User, data: TextInput) -> None:
    before = {
        row.locale: row.text
        for row in session.scalars(select(SiteText).where(SiteText.key == data.key))
    }
    after = {Locale.ru: data.ru, Locale.ky: data.ky}
    if data.key.startswith(mail.PREFIX):
        for locale, text in after.items():
            _check_letter(data.key, locale, text)
    languages = [locale for locale in Locale if after[locale] != before.get(locale)]
    for locale in languages:
        row, text = session.get(SiteText, (data.key, locale)), after[locale]
        if text is not None:
            session.merge(SiteText(key=data.key, locale=locale, text=text))
        elif row:
            session.delete(row)
    if languages:
        audit.record(
            session,
            "site.text_changed",
            "user",
            actor.id,
            actor=actor.id,
            key=data.key,
            languages=[locale.value for locale in languages],
        )
    session.commit()


def _fields(text: str) -> set[str]:
    """The names in braces. A field may not reach into a value or format it."""
    try:
        parts = list(Formatter().parse(text))
    except ValueError:
        raise AppError(422, "bad_text", "Unmatched brace") from None
    if any(spec or conversion for _, _, spec, conversion in parts):
        raise AppError(422, "bad_text", "Only plain names may stand in braces")
    return {name for _, name, _, _ in parts if name is not None}


def _check_letter(key: str, locale: Locale, text: str | None) -> None:
    original = mail.originals(locale).get(key)
    if original is None:
        raise AppError(404, "not_found", "No such letter")
    if text is None:
        return
    if _fields(text) != _fields(original):
        raise AppError(422, "bad_text", "The names in braces must stay as they are")
    if key.endswith(".subject") and len(text.splitlines()) > 1:
        raise AppError(422, "bad_text", "A subject is one line")
