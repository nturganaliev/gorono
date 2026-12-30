"""Reading and making Excel tables, whatever is in them. Used by every import."""

import io
import zipfile
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from openpyxl import load_workbook
from xlsxwriter import Workbook

from app.core.errors import AppError

MAX_BYTES = 2_000_000
MAX_UNPACKED = 30_000_000  # a small file can unpack to gigabytes
HEADING_ROWS = 10  # a title may stand above the headings
# Letters that look the same: «Вариант А» may be typed on either keyboard.
LOOKALIKES = str.maketrans("авсе", "abce")


@dataclass(frozen=True)
class Cell:
    text: str = ""
    is_formula: bool = False  # or the error a formula left behind
    is_date: bool = False


@dataclass(frozen=True)
class Row:
    number: int  # as Excel shows it
    cells: dict[str, Cell]


def key(text: str) -> str:
    """Spelling that differs only in case, spaces or ё is the same."""
    return " ".join(text.split()).casefold().replace("ё", "е")


def _cell(source: Any) -> Cell:
    value = source.value
    if value is None:
        return Cell()
    if isinstance(value, float) and value.is_integer():
        value = int(value)  # Excel keeps the school code 5 as 5.0
    return Cell(
        text=" ".join(str(value).split()),
        is_formula=source.data_type in {"f", "e"},
        is_date=source.is_date,
    )


def read(
    data: bytes,
    columns: Mapping[str, Collection[str]],
    *,
    required: Collection[str],
    maximum: int,
    too_many: AppError,
    empty: AppError,
    not_enough: Collection[str] = (),
    formulas: bool = False,
) -> list[Row]:
    """Every filled row under the headings.

    `columns`: a name for each column and the headings it may have. A row with nothing but
    `not_enough` columns is taken for an empty one. `formulas` shows formulas as such, instead
    of the values that some program has calculated for them.
    """
    if len(data) > MAX_BYTES:
        raise AppError(413, "file_too_large", "The file is too large")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(part.file_size for part in archive.infolist()) > MAX_UNPACKED:
                raise AppError(413, "file_too_large", "The file is too large")
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=not formulas)
        sheet = book.worksheets[0]
        sheet.reset_dimensions()  # some programs write a wrong size
        found = _rows(sheet.iter_rows(), columns, required, maximum, too_many, not_enough)
    except AppError:
        raise
    except Exception as exc:  # a damaged file can fail anywhere inside the parser
        raise AppError(422, "file_unreadable", "Not an Excel file (.xlsx)") from exc
    if not found:
        raise empty
    return found


def _rows(
    lines: Iterable[Sequence[Any]],
    columns: Mapping[str, Collection[str]],
    required: Collection[str],
    maximum: int,
    too_many: AppError,
    not_enough: Collection[str],
) -> list[Row]:
    def heading(text: str) -> str:
        return key(text).translate(LOOKALIKES)

    names = {heading(text): name for name, texts in columns.items() for text in texts}
    places: dict[int, str] = {}
    found: list[Row] = []
    for number, line in enumerate(lines, 1):
        cells = [_cell(source) for source in line]
        if not places:
            seen = {x: names[h] for x, c in enumerate(cells) if (h := heading(c.text)) in names}
            if set(seen.values()) >= set(required):
                places = seen
            elif number >= HEADING_ROWS:
                break
            continue
        row = {name: cells[x] if x < len(cells) else Cell() for x, name in places.items()}
        if any(cell.text for name, cell in row.items() if name not in not_enough):
            found.append(Row(number, row))
        if len(found) > maximum:
            raise too_many
    if not places:
        raise AppError(422, "file_columns", "The headings are missing")
    return found


def template(
    sheet: str, headings: Sequence[str], help_sheet: str, help_lines: Sequence[Sequence[str]]
) -> bytes:
    """An empty table, and a second sheet that explains it. Examples there are never imported."""
    file = io.BytesIO()
    with Workbook(file, {"in_memory": True}) as book:
        table, notes = book.add_worksheet(sheet), book.add_worksheet(help_sheet)
        bold = book.add_format({"bold": True, "text_wrap": True, "valign": "top"})
        # As text: otherwise Excel turns an answer like 1-2 into a date.
        plain = book.add_format({"num_format": "@", "text_wrap": True, "valign": "top"})
        table.freeze_panes(1, 0)
        table.set_column(0, len(headings) - 1, 30, plain)
        for x, text in enumerate(headings):
            table.write_string(0, x, text, bold)
        notes.set_column(0, 0, 60)
        notes.set_column(1, len(headings), 30)
        for y, line in enumerate(help_lines):
            for x, text in enumerate(line):
                notes.write_string(y, x, text, plain)
    return file.getvalue()
