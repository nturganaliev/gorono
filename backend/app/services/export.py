"""Results as CSV or Excel files. `services/results.py` decides what may be in them."""

import csv
import io
from collections.abc import Iterable
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session
from xlsxwriter import Workbook

from app.core.config import get_settings
from app.core.errors import AppError
from app.models import User
from app.models.enums import Locale, Role
from app.schemas.assignment import Score
from app.schemas.organization import PersonPassword
from app.schemas.results import AnswerRow, Average, ExportFormat, ExportKind, QuestionResults
from app.schemas.survey import Line, SurveyContent
from app.services import audit, results
from app.services.results import Audience, StoredAnswers

Cell = str | int | float
Table = list[list[Cell]]

SUMMARY_HEAD = {
    Locale.ru: ["№", "Вопрос", "Ответ", "Количество", "% ответивших"],
    Locale.ky: ["№", "Суроо", "Жооп", "Саны", "Жооп бергендердин %"],
}
ANSWERS_HEAD = {
    Locale.ru: ["ФИО", "Школа", "Должность", "Попытка", "Отправлено"],
    Locale.ky: ["Аты-жөнү", "Мектеп", "Кызматы", "Аракет", "Жөнөтүлдү"],
}
PUBLIC_LINK = Line(ru="Публичная ссылка", ky="Ачык шилтеме")
# Only if the survey has points.
SUMMARY_POINTS = {
    Locale.ru: ["Баллы", "Средний балл", "Максимум"],
    Locale.ky: ["Упай", "Орточо упай", "Эң көбү"],
}
SUMMARY_TEST = {
    Locale.ru: ["Правильный ответ", "Средний балл", "Максимум"],
    Locale.ky: ["Туура жооп", "Орточо упай", "Эң көбү"],
}
COUNTED = {Locale.ru: "Засчитан", Locale.ky: "Эсепке алынды"}
YES = {Locale.ru: "Да", Locale.ky: "Ооба"}
AVERAGE = {
    Locale.ru: ["Средний балл", "Средний максимум", "Средний результат, %"],
    Locale.ky: ["Орточо упай", "Орточо эң көп упай", "Орточо жыйынтык, %"],
}
ANSWERS_POINTS = {
    Locale.ru: ["Баллы", "Максимум", "Результат, %"],
    Locale.ky: ["Упай", "Эң көбү", "Жыйынтык, %"],
}
PASSWORDS_HEAD = {
    Locale.ru: ["ФИО", "Должность", "Школа", "Email", "Временный пароль", "Сообщение"],
    Locale.ky: ["Аты-жөнү", "Кызматы", "Мектеп", "Email", "Убактылуу сырсөз", "Билдирүү"],
}
PASSWORD_MESSAGE = {
    Locale.ru: "Платформа Гороно: {site}\nEmail: {email}\nВременный пароль: {password}",
    Locale.ky: "Гороно платформасы: {site}\nEmail: {email}\nУбактылуу сырсөз: {password}",
}
ROLES = {
    Role.SCHOOL_DIRECTOR: Line(ru="Директор", ky="Директор"),
    Role.SCHOOL_DEPUTY: Line(ru="Завуч", ky="Завуч"),
    Role.TEACHER: Line(ru="Преподаватель", ky="Мугалим"),
    Role.SCHOOL_ORGANIZER: Line(
        ru="Организатор внеклассной работы", ky="Класстан тышкаркы иштердин уюштуруучусу"
    ),
    Role.DEVELOPMENT_SPECIALIST: Line(
        ru="Специалист центра развития", ky="Өнүктүрүү борборунун адиси"
    ),
}


def _text(line: Line, locale: Locale) -> str:
    return str(getattr(line, locale)) or line.ru or line.ky


def _summary(questions: list[QuestionResults], average: Average | None, locale: Locale) -> Table:
    scored = any(question.maximum_points is not None for question in questions)
    is_test = any(question.right for question in questions)
    more = SUMMARY_TEST[locale] if is_test else SUMMARY_POINTS[locale]
    table: Table = [[*SUMMARY_HEAD[locale], *(more if scored else [])]]
    for number, question in enumerate(questions, 1):
        text = _text(question.text, locale)
        for option in question.options:
            share = round(100 * option.count / question.answered, 1) if question.answered else 0
            row: list[Cell] = [number, text, _text(option.text, locale), option.count, share]
            if question.maximum_points is not None:
                worth: Cell = option.points or 0
                if is_test:
                    worth = YES[locale] if option.correct else ""
                earned = "" if question.average_points is None else question.average_points
                row += [worth, earned, question.maximum_points]
            table.append(row)
        if not question.options:
            written = question.texts or []
            # Without the texts, at least how many people wrote something.
            table += [[number, text, value, "", ""] for value in written] or [
                [number, text, "", question.answered, ""]
            ]
    if average:
        values = (average.points, average.maximum, average.percent)
        table += [
            ["", name, "", value] for name, value in zip(AVERAGE[locale], values, strict=True)
        ]
    return table


def _earned(score: Score | None) -> list[Cell]:
    if not score:
        return []
    return [score.points, score.maximum, "" if score.percent is None else score.percent]


def _answers(
    content: SurveyContent, rows: list[tuple[AnswerRow, StoredAnswers]], locale: Locale
) -> Table:
    questions = [q for section in content.sections for q in section.questions]
    options = {str(o.id): _text(o.text, locale) for q in questions for o in q.options}
    zone = ZoneInfo(get_settings().timezone)

    def cell(value: str | list[str], *, is_choice: bool) -> str:
        chosen = value if isinstance(value, list) else [value]
        return "; ".join(options[id_] for id_ in chosen) if is_choice and value else str(value)

    scored = any(row.score for row, _ in rows)
    several = any(row.counted is False for row, _ in rows)  # attempts of one person at a test
    table: Table = [
        [
            *ANSWERS_HEAD[locale],
            *(_text(q.text, locale) for q in questions),
            *(ANSWERS_POINTS[locale] if scored else []),
            *([COUNTED[locale]] if several else []),
        ]
    ]
    for row, given in rows:
        school = Line(ru=row.school.name_ru, ky=row.school.name_ky) if row.school else Line()
        table.append(
            [
                " ".join(filter(None, [row.last_name, row.first_name, row.middle_name])),
                _text(school, locale),
                _text(ROLES[row.role] if row.role else PUBLIC_LINK, locale),
                row.attempt_number,
                f"{row.submitted_at.astimezone(zone):%d.%m.%Y %H:%M}",
                *(cell(given.get(str(q.id), ""), is_choice=bool(q.options)) for q in questions),
                *_earned(row.score),
                *([YES[locale] if row.counted else ""] if several else []),
            ]
        )
    return table


def _csv_cell(cell: Cell) -> Cell:
    if isinstance(cell, float):
        return str(cell).replace(".", ",")  # Excel with Russian settings reads 12.5 as 12 May
    # A cell that starts like a formula would be run by Excel when the file is opened.
    if isinstance(cell, str) and cell.lstrip()[:1] in {"=", "+", "-", "@"}:
        return f"'{cell}"
    return cell


def to_csv(table: Iterable[list[Cell]]) -> bytes:
    # The byte order mark and semicolons are what Excel expects with Russian settings.
    file = io.StringIO(newline="")
    csv.writer(file, delimiter=";").writerows([_csv_cell(c) for c in row] for row in table)
    return file.getvalue().encode("utf-8-sig")


def passwords(people: list[PersonPassword], locale: Locale) -> bytes:
    """The list an administrator hands out, with a message ready for each person."""
    site = get_settings().app_base_url
    table: Table = [[*PASSWORDS_HEAD[locale]]]
    for person in people:
        school = (
            (person.school.name_ky if locale == Locale.ky else person.school.name_ru)
            if (person.school)
            else ""
        )
        text = PASSWORD_MESSAGE[person.locale].format(
            site=site, email=person.email, password=person.password
        )
        role = _text(ROLES[person.role], locale)
        table.append([person.name, role, school, person.email, person.password, text])
    return to_xlsx(table)


def to_xlsx(table: Table) -> bytes:
    file = io.BytesIO()
    with Workbook(file, {"in_memory": True}) as book:
        sheet = book.add_worksheet()
        bold = book.add_format({"bold": True, "text_wrap": True, "valign": "top"})
        wrap = book.add_format({"text_wrap": True, "valign": "top"})
        sheet.freeze_panes(1, 0)
        sheet.set_column(0, max(len(row) for row in table) - 1, 28)
        for y, row in enumerate(table):
            for x, cell in enumerate(row):
                style = wrap if y else bold
                # write_string never makes a formula or a link out of an answer.
                if isinstance(cell, str):
                    sheet.write_string(y, x, cell, style)
                else:
                    sheet.write_number(y, x, cell, style)
    return file.getvalue()


def export(
    session: Session,
    actor: User,
    assignment_id: UUID,
    audience: Audience,
    kind: ExportKind,
    format_: ExportFormat,
    locale: Locale,
) -> bytes:
    if kind == ExportKind.ANSWERS:
        table = _answers(*results.all_answers(session, actor, assignment_id, audience), locale)
    else:
        _, found = results.results(session, actor, assignment_id, audience)
        if found.hidden:
            raise AppError(409, "results_hidden", "These results are not available yet")
        table = _summary(found.questions, found.average, locale)
    audit.record(
        session,
        "results.exported",
        "assignment",
        assignment_id,
        actor=actor.id,
        kind=kind,
        format=format_,
    )
    session.commit()
    return to_csv(table) if format_ == ExportFormat.CSV else to_xlsx(table)
