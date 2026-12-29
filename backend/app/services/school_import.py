"""Schools from the Ministry of Education register, collected in one Excel file.

Loaded once from the server; afterwards administrators keep the list themselves, so a school
that is already here is never changed.
"""

import io
import re
from dataclasses import dataclass, field

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Place, School
from app.schemas.organization import SchoolInput
from app.services import audit

SHEET = "Schools"
OBLAST = "Naryn"
COLUMNS = {
    "oblast": "Oblast / city of national status",
    "district": "District / city",
    "village": "Village / town (Russian)",
    "name_ru": "School name (Russian)",
    "name_ky": "School name (Kyrgyz)",
    "address": "Address (Russian)",
    "code": "OKPO code",
}
DISTRICTS = {
    "Naryn city": "город Нарын",
    "Ak-Talaa district": "Ак-Талинский район",
    "At-Bashy district": "Ат-Башинский район",
    "Jumgal district": "Жумгальский район",
    "Kochkor district": "Кочкорский район",
    "Naryn district": "Нарынский район",
}
MISSPELT = re.compile(r"\bоб[щш]ео\w*вательная\b", re.IGNORECASE)
OPENING, CLOSING = "“«", "”»"


@dataclass
class Loaded:
    added: int = 0
    known: int = 0
    unknown_villages: list[str] = field(default_factory=list)


def load(session: Session, data: bytes) -> Loaded:
    places = {(p.parent_id, p.name_ru): p for p in session.scalars(select(Place))}
    districts = {p.name_ru: p for p in places.values()}
    known = set(session.scalars(select(School.code)))
    result = Loaded()
    for row in _rows(data):
        if row["oblast"] != OBLAST:
            continue
        if row["code"] in known:
            result.known += 1
            continue
        district = districts.get(DISTRICTS.get(row["district"], ""))
        if not district:
            raise AppError(422, "file_columns", f"Unknown district: {row['district']}")
        place = places.get((district.id, row["village"]))
        if not place:
            place = district
            # Naryn city has no villages, and its own name stands in this column.
            if row["village"] and row["district"] != "Naryn city":
                result.unknown_villages.append(f"{district.name_ru}: {row['village']}")
        values = SchoolInput(
            code=row["code"],
            name_ru=plain_ru(row["name_ru"]),
            name_ky=plain_ky(row["name_ky"]),
            address=street(row["address"]),
            place_id=place.id,
        )
        school = School(**values.model_dump())
        session.add(school)
        session.flush()
        known.add(school.code)
        audit.record(
            session, "school.created", "school", school.id, actor=None, school_id=school.id
        )
        result.added += 1
    session.commit()
    return result


def _rows(data: bytes) -> list[dict[str, str]]:
    try:
        sheet = load_workbook(io.BytesIO(data), read_only=True, data_only=True)[SHEET]
        lines = [
            [" ".join(str(cell).split()) if cell is not None else "" for cell in line]
            for line in sheet.iter_rows(values_only=True)
        ]
        at = {name: lines[0].index(heading) for name, heading in COLUMNS.items()}
    except Exception as exc:  # a damaged file can fail anywhere inside the parser
        raise AppError(422, "file_unreadable", "Not the Excel file with the schools") from exc
    return [{name: line[x] for name, x in at.items()} for line in lines[1:]]


def plain_ru(name: str) -> str:
    """Учреждение “Школа имени N” -> Школа имени N."""
    # The register spells this word in five more ways.
    name = MISSPELT.sub(lambda word: word[0][0] + "бщеобразовательная", name)
    prefix = "Учреждение "
    return _unquote(name.removeprefix(prefix)) if name.startswith(prefix) else name


def plain_ky(name: str) -> str:
    """“N атындагы мектеп” мекемеси -> N атындагы мектеп."""
    match = re.fullmatch(rf"(.+[{CLOSING}]) ?(?:мекемеси|мектеби)", name, re.IGNORECASE)
    return _unquote(match[1]) if match else name


def _unquote(name: str) -> str:
    """Drops the outer quotes. The register often has only one of a pair."""
    name = name[1:].strip() if name[0] in OPENING + CLOSING else name
    name = name[:-1] if name[-1] in CLOSING else name
    opened = sum(name.count(mark) for mark in OPENING)
    closed = sum(name.count(mark) for mark in CLOSING)
    if opened > closed:
        return name + CLOSING[0]
    return OPENING[0] + name if closed > opened else name


def street(address: str) -> str:
    """The oblast, district and village are stored as the place."""
    region, comma, rest = address.partition(", ")
    return rest if comma and "обл" in region else address
