"""Adding questions to a draft from an Excel file.

The file is checked as a whole and shown first; nothing is stored. To confirm, the same file is
sent again and read again, so what the browser says about its contents is never trusted. All
questions are added in one transaction, or none. The type of assessment decides what the
columns mean (`services/question_formats.py`).
"""

import hashlib
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Survey, User
from app.models.enums import Locale, SurveyStatus
from app.schemas.survey import (
    ImportedRow,
    Line,
    Marking,
    QuestionCheck,
    RowState,
    SurveyContent,
)
from app.services import spreadsheet, surveys
from app.services.question_formats import FORMATS, Parsed, QuestionFormat

MAX_QUESTIONS = 200
SHEETS = {Locale.ru: ("Вопросы", "Как заполнить"), Locale.ky: ("Суроолор", "Кантип толтуруу")}

Text = tuple[str, ...]


def _format(survey: Survey) -> QuestionFormat:
    if survey.assessment_type not in FORMATS:
        raise AppError(409, "import_unavailable", "Questions of this type cannot be imported yet")
    return FORMATS[survey.assessment_type]


def _survey(session: Session, survey_id: UUID) -> Survey:
    survey = session.get(Survey, survey_id)
    if not survey:
        raise AppError(404, "not_found", "Survey not found")
    if survey.status == SurveyStatus.ARCHIVED:
        raise AppError(409, "survey_archived", "Restore the survey first")
    return survey


def template(session: Session, survey_id: UUID, locale: Locale) -> bytes:
    survey = _survey(session, survey_id)
    languages = SurveyContent.model_validate(survey.draft).languages
    headings, lines = _format(survey).template(languages, locale)
    sheet, help_sheet = SHEETS[locale]
    return spreadsheet.template(sheet, headings, help_sheet, lines)


def _read(survey: Survey, data: bytes, with_points: bool) -> tuple[list[Parsed], list[ImportedRow]]:
    """What every row says, and what would become of it in this draft."""
    content = SurveyContent.model_validate(survey.draft)
    languages = content.languages
    form = _format(survey)
    rows = spreadsheet.read(
        data,
        form.columns(languages),
        required=form.required(languages),
        maximum=MAX_QUESTIONS,
        too_many=AppError(422, "file_many_questions", f"More than {MAX_QUESTIONS} questions"),
        empty=AppError(422, "file_no_questions", "No questions in the file"),
        formulas=True,
    )
    parsed = [form.parse(row, languages, with_points=with_points) for row in rows]

    def normal(line: Line) -> Text:
        return tuple(spreadsheet.key(getattr(line, one)) for one in languages)

    # The same question with the same answers, in any order, is a duplicate.
    known: dict[Text, list[frozenset[Text]]] = {}
    for section in content.sections:
        for question in section.questions:
            options = frozenset(normal(option.text) for option in question.options)
            known.setdefault(normal(question.text), []).append(options)
    shown = []
    for item in parsed:
        same_text = known.setdefault(normal(item.text), [])
        options = frozenset(normal(text) for text in item.options)
        if item.problems:
            state = RowState.INVALID
        elif options in same_text:
            state = RowState.DUPLICATE
        else:
            state = RowState.SIMILAR if same_text else RowState.NEW
            same_text.append(options)
        shown.append(
            ImportedRow(
                number=item.number,
                text=item.text,
                options=item.options,
                points=list(item.marking.points.values()),
                problems=item.problems,
                state=state,
            )
        )
    return parsed, shown


def _digest(data: bytes, with_points: bool) -> str:
    """Of the file and of the choice made for it: both must be the ones that were shown."""
    return hashlib.sha256(data + bytes([with_points])).hexdigest()


def check(session: Session, survey_id: UUID, data: bytes, *, with_points: bool) -> QuestionCheck:
    survey = _survey(session, survey_id)
    _, rows = _read(survey, data, with_points)
    return QuestionCheck(digest=_digest(data, with_points), revision=survey.revision, rows=rows)


def confirm(
    session: Session,
    actor: User,
    survey_id: UUID,
    data: bytes,
    digest: str,
    revision: int,
    *,
    with_points: bool,
) -> tuple[Survey, list[ImportedRow]]:
    survey = surveys.editable(session, survey_id, revision)
    if _digest(data, with_points) != digest:
        raise AppError(409, "file_changed", "This is not the file that was checked")
    parsed, rows = _read(survey, data, with_points)
    if any(row.state == RowState.INVALID for row in rows):
        raise AppError(422, "import_invalid", "Correct the rows with errors first")
    new = [item for item, row in zip(parsed, rows, strict=True) if row.state != RowState.DUPLICATE]
    if not new:
        raise AppError(422, "import_nothing", "All these questions are already in the survey")
    marking = Marking(
        points={id_: value for item in new for id_, value in item.marking.points.items()},
        correct={id_ for item in new for id_ in item.marking.correct},
    )
    questions = [item.question for item in new if item.question]
    surveys.add_questions(session, actor, survey, questions, marking)
    return survey, rows
