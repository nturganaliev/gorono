"""Inviting many people at once from an Excel file.

Nothing is stored while the file is checked: the page shows what was understood, then sends
the people back to be invited.
"""

import io
import zipfile
from collections import Counter
from collections.abc import Iterable
from uuid import UUID

from openpyxl import load_workbook
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session
from xlsxwriter import Workbook

from app.core.errors import AppError
from app.models import Place, School, User
from app.models.enums import SCHOOLLESS_ROLES, Locale, Role, UserStatus
from app.repositories import users
from app.schemas.organization import MAX_IMPORT, ImportRow, InvitationInput
from app.services.export import ROLES

MAX_BYTES = 2_000_000
MAX_UNPACKED = 30_000_000  # a small file can unpack to gigabytes
HEADING_ROWS = 10  # a title may stand above the headings
TEMPLATE_ROWS = 1000

COLUMNS = {
    "last_name": {Locale.ru: "Фамилия", Locale.ky: "Фамилиясы"},
    "first_name": {Locale.ru: "Имя", Locale.ky: "Аты"},
    "middle_name": {Locale.ru: "Отчество", Locale.ky: "Атасынын аты"},
    "role": {Locale.ru: "Должность", Locale.ky: "Кызматы"},
    "district": {Locale.ru: "Район", Locale.ky: "Район"},
    "school": {Locale.ru: "Школа", Locale.ky: "Мектеп"},
    "email": {Locale.ru: "Email", Locale.ky: "Email"},
    "locale": {Locale.ru: "Язык писем", Locale.ky: "Каттардын тили"},
}
REQUIRED = {"last_name", "first_name", "role", "school", "email"}
LANGUAGES = {Locale.ky: "Кыргызча", Locale.ru: "Русский"}
SCHOOL_DISTRICT = {Locale.ru: "Район школы", Locale.ky: "Мектептин району"}
SHEETS = {Locale.ru: ("Сотрудники", "Списки"), Locale.ky: ("Кызматкерлер", "Тизмелер")}


def _key(text: str) -> str:
    """Spelling that differs only in case, spaces or ё is the same name."""
    return " ".join(text.split()).casefold().replace("ё", "е")


def _cell(value: object) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)  # Excel keeps the school code 5 as 5.0
    return "" if value is None else " ".join(str(value).split())


def _active_schools(session: Session) -> list[School]:
    query = select(School).where(School.is_active).order_by(School.name_ru, School.code)
    return list(session.scalars(query))


def _school_label(school: School, locale: Locale, names: Counter[str]) -> str:
    name = school.name_ky if locale == Locale.ky else school.name_ru
    return name if names[_key(name)] == 1 else school.code


def _districts(session: Session) -> dict[UUID, Place]:
    """Every place -> its district or city. An oblast has none."""
    places = {place.id: place for place in session.scalars(select(Place))}
    found = {}
    for place in places.values():
        district = place
        while district.parent_id and places[district.parent_id].parent_id:
            district = places[district.parent_id]
        if district.parent_id:
            found[place.id] = district
    return found


def template(session: Session, locale: Locale) -> bytes:
    """An empty table with lists to choose the role, school and language from."""
    districts = _districts(session)

    def district_of(school: School) -> str:
        place = districts.get(school.place_id) if school.place_id else None
        return str(getattr(place, f"name_{locale}")) if place else ""

    # The schools of one district stand together, so that the table can show only them.
    schools = sorted(_active_schools(session), key=lambda s: (not district_of(s), district_of(s)))
    names = Counter(_key(s.name_ky if locale == Locale.ky else s.name_ru) for s in schools)
    choices = {
        "role": [str(getattr(line, locale)) for line in ROLES.values()],
        "district": sorted({district_of(school) for school in schools} - {""}),
        "school": [_school_label(school, locale, names) for school in schools],
        "locale": list(LANGUAGES.values()),
    }
    file = io.BytesIO()
    with Workbook(file, {"in_memory": True}) as book:
        people, lists = (book.add_worksheet(name) for name in SHEETS[locale])
        bold = book.add_format({"bold": True})
        people.freeze_panes(1, 0)
        people.set_column(0, len(COLUMNS) - 1, 26)
        lists.set_column(0, len(choices), 40)
        for x, (column, heading) in enumerate(COLUMNS.items()):
            people.write_string(0, x, heading[locale], bold)
            if column not in choices:
                continue
            y = list(choices).index(column)
            lists.write_string(0, y, heading[locale], bold)
            for n, choice in enumerate(choices[column], 1):
                lists.write_string(n, y, choice)
            last = max(len(choices[column]) + 1, 2)
            source = f"{SHEETS[locale][1]}!${'ABCD'[y]}$2:${'ABCD'[y]}${last}"
            if column == "school":
                chosen = f"${'ABCDEFGH'[list(COLUMNS).index('district')]}2"
                of_school = f"{SHEETS[locale][1]}!$E$2:$E${last}"
                lists.write_string(0, 4, SCHOOL_DISTRICT[locale], bold)
                for n, school in enumerate(schools, 1):
                    lists.write_string(n, 4, district_of(school))
                source = (
                    f'IF({chosen}="",{source},OFFSET({SHEETS[locale][1]}!$C$1,'
                    f"MATCH({chosen},{of_school},0),0,COUNTIF({of_school},{chosen}),1))"
                )
            people.data_validation(
                1, x, TEMPLATE_ROWS, x, {"validate": "list", "source": f"={source}"}
            )
    return file.getvalue()


def _table(data: bytes) -> list[tuple[int, dict[str, str]]]:
    """(row number in Excel, column -> text) for every filled row under the headings."""
    unreadable = AppError(422, "file_unreadable", "Not an Excel file (.xlsx)")
    if len(data) > MAX_BYTES:
        raise AppError(413, "file_too_large", "The file is too large")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(part.file_size for part in archive.infolist()) > MAX_UNPACKED:
                raise AppError(413, "file_too_large", "The file is too large")
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheet = book.worksheets[0]
        sheet.reset_dimensions()  # some programs write a wrong size
        return _rows(sheet.iter_rows(values_only=True))
    except AppError:
        raise
    except Exception as exc:  # a damaged file can fail anywhere inside the parser
        raise unreadable from exc


def _rows(cells: Iterable[tuple[object, ...]]) -> list[tuple[int, dict[str, str]]]:
    headings = {_key(text): name for name, texts in COLUMNS.items() for text in texts.values()}
    columns: dict[int, str] = {}
    found: list[tuple[int, dict[str, str]]] = []
    for number, values in enumerate(cells, 1):
        texts = [_cell(value) for value in values]
        if not columns:
            names = {x: headings[_key(t)] for x, t in enumerate(texts) if _key(t) in headings}
            if set(names.values()) >= REQUIRED:
                columns = names
            elif number >= HEADING_ROWS:
                break
            continue
        row = {name: texts[x] if x < len(texts) else "" for x, name in columns.items()}
        # The chosen district or language alone is not a person.
        if any(text for name, text in row.items() if name not in ("district", "locale")):
            found.append((number, row))
        if len(found) > MAX_IMPORT:
            raise AppError(422, "file_too_many", f"More than {MAX_IMPORT} people")
    if not columns:
        raise AppError(422, "file_columns", "The headings are missing")
    if not found:
        raise AppError(422, "file_empty", "No people in the file")
    return found


def check(session: Session, data: bytes, default_locale: Locale) -> list[ImportRow]:
    table = _table(data)
    roles = {_key(text): role for role, line in ROLES.items() for text in (line.ru, line.ky)}
    languages = {_key(name): locale for locale, name in LANGUAGES.items()}
    schools: dict[str, set[UUID]] = {}
    in_district: dict[str, set[UUID]] = {}
    districts = _districts(session)
    for school in _active_schools(session):
        if place := districts.get(school.place_id) if school.place_id else None:
            for name in (place.name_ru, place.name_ky):
                in_district.setdefault(_key(name), set()).add(school.id)
        for name in (school.code, school.name_ru, school.name_ky):
            schools.setdefault(_key(name), set()).add(school.id)

    emails = Counter(row["email"].lower() for _, row in table)
    taken = set(
        session.scalars(
            select(User.email).where(
                User.email.in_(list(emails)), User.status != UserStatus.EMAIL_UNVERIFIED
            )
        )
    )
    rows = [
        _check_row(
            number, row, roles, languages, schools, in_district, emails, taken, default_locale
        )
        for number, row in table
    ]
    _check_directors(session, rows)
    return rows


def _check_directors(session: Session, rows: list[ImportRow]) -> None:
    """One director per school, counting those in the file."""
    led = {user.membership.school_id for user in users.directors(session) if user.membership}
    new = [r for r in rows if r.person and r.person.role == Role.SCHOOL_DIRECTOR]
    in_file = Counter(row.person.school_id for row in new if row.person)
    for row in new:
        school_id = row.person.school_id if row.person else None
        if school_id in led:
            row.problems.append("director_taken")
        elif in_file[school_id] > 1:
            row.problems.append("director_twice")
        if row.problems:
            row.person = None


def _check_row(
    number: int,
    row: dict[str, str],
    roles: dict[str, Role],
    languages: dict[str, Locale],
    schools: dict[str, set[UUID]],
    in_district: dict[str, set[UUID]],
    emails: Counter[str],
    taken: set[str],
    default_locale: Locale,
) -> ImportRow:
    role = roles.get(_key(row["role"]))
    matches = schools.get(_key(row["school"]), set())
    district = row.get("district", "")  # tables downloaded earlier have no such column
    nearby = matches & in_district.get(_key(district), set()) if district else matches
    email, language = row["email"].lower(), row.get("locale", "")
    locale = languages.get(_key(language)) if language else default_locale
    problems = []
    if not role:
        problems.append("role")
    if role in SCHOOLLESS_ROLES:
        if row["school"]:
            problems.append("school_not_needed")
    elif matches and not nearby:
        problems.append("district")
    elif len(nearby) != 1:  # two schools with one name: the district or the code says which
        problems.append("school")
    if not locale:
        problems.append("locale")
    if email in taken:
        problems.append("email_taken")
    elif email and emails[email] > 1:
        problems.append("email_twice")

    needs_school = role not in SCHOOLLESS_ROLES and len(nearby) == 1
    person = None
    try:
        person = InvitationInput.model_validate(
            {
                "last_name": row["last_name"],
                "first_name": row["first_name"],
                "middle_name": row.get("middle_name", ""),
                "email": email,
                "role": role,
                "school_id": next(iter(nearby)) if needs_school else None,
                "locale": locale,
            }
        )
    except ValidationError as exc:
        fields = {str(error["loc"][0]) for error in exc.errors() if error["loc"]}
        problems += [name for name in COLUMNS if name in fields and name not in problems]
    return ImportRow(
        number=number,
        name=" ".join(
            filter(None, [row["last_name"], row["first_name"], row.get("middle_name", "")])
        ),
        role=row["role"],
        school=row["school"],
        email=row["email"],
        problems=problems,
        person=None if problems else person,
    )
