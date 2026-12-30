"""Survey content. Drafts may be incomplete; `problems` says what blocks publishing."""

from collections import Counter
from collections.abc import Iterator
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, computed_field, model_validator

from app.models.enums import AnonymityMode, AssessmentType, Locale, SurveyKind, SurveyStatus
from app.schemas.category import CategoryOut
from app.schemas.common import Code, Input, Output, text_type


class QuestionType(StrEnum):
    """The types used in Gorono's existing forms (ADR 0004)."""

    SHORT_TEXT = "SHORT_TEXT"
    LONG_TEXT = "LONG_TEXT"
    SINGLE_CHOICE = "SINGLE_CHOICE"
    DROPDOWN = "DROPDOWN"
    MULTIPLE_CHOICE = "MULTIPLE_CHOICE"


class Scale(StrEnum):
    """For answers that go in order: which end of the list is the good one."""

    BEST_FIRST = "BEST_FIRST"
    BEST_LAST = "BEST_LAST"


CHOICE_TYPES = {QuestionType.SINGLE_CHOICE, QuestionType.DROPDOWN, QuestionType.MULTIPLE_CHOICE}
SCALE_TYPES = {QuestionType.SINGLE_CHOICE, QuestionType.DROPDOWN}


MAX_QUESTIONS = 200  # in a section
MAX_SECTIONS = 50


class Line(Input):
    ru: Annotated[str, text_type(1000, 0)] = ""
    ky: Annotated[str, text_type(1000, 0)] = ""


class Paragraph(Input):
    ru: Annotated[str, text_type(5000, 0)] = ""
    ky: Annotated[str, text_type(5000, 0)] = ""


class Option(Input):
    id: UUID
    text: Line


class Question(Input):
    id: UUID
    type: QuestionType
    text: Line
    hint: Line = Line()
    required: bool = True
    options: list[Option] = Field(default_factory=list, max_length=100)
    # Only for showing results, so the draft's value also serves versions published before it.
    scale: Scale | None = None
    keep_order: bool = False  # even if the survey shuffles the options

    @model_validator(mode="after")
    def options_match_type(self) -> "Question":
        if self.options and self.type not in CHOICE_TYPES:
            raise ValueError("Text questions have no options")
        if self.scale and self.type not in SCALE_TYPES:
            raise ValueError("Only a question with one answer can have a scale")
        return self


class Section(Input):
    id: UUID
    title: Line = Line()
    description: Paragraph = Paragraph()
    questions: list[Question] = Field(default_factory=list, max_length=MAX_QUESTIONS)


class SurveyContent(Input):
    languages: Annotated[list[Locale], Field(min_length=1)]
    title: Line
    description: Paragraph = Paragraph()
    shuffle_options: bool = False  # another order for every person
    sections: list[Section] = Field(default_factory=list, max_length=MAX_SECTIONS)

    @model_validator(mode="after")
    def no_duplicates(self) -> "SurveyContent":
        if len(set(self.languages)) != len(self.languages):
            raise ValueError("Languages must not repeat")
        ids = Counter(self._ids())
        if ids and max(ids.values()) > 1:
            raise ValueError("Ids must be unique within a survey")
        return self

    def _ids(self) -> Iterator[UUID]:
        for section in self.sections:
            yield section.id
            for question in section.questions:
                yield question.id
                yield from (option.id for option in question.options)


ProblemCode = Literal[
    "title_missing",
    "no_questions",
    "section_empty",
    "question_text_missing",
    "too_few_options",
    "option_text_missing",
    "options_repeat",
    "points_incomplete",
    "not_a_choice",
    "correct_missing",
]


class Problem(BaseModel):
    code: ProblemCode
    section_id: UUID | None = None
    question_id: UUID | None = None


def problems(content: SurveyContent) -> list[Problem]:
    def missing(text: Line | Paragraph) -> bool:
        return any(not getattr(text, language) for language in content.languages)

    def partial(text: Line | Paragraph) -> bool:
        """Optional text may be absent, but not in only one of the languages."""
        return missing(text) and any(getattr(text, language) for language in content.languages)

    found = []
    if missing(content.title) or partial(content.description):
        found.append(Problem(code="title_missing"))
    if not any(section.questions for section in content.sections):
        found.append(Problem(code="no_questions"))
    for section in content.sections:
        # A section without questions is a page of information, so it needs some text.
        informs = not missing(section.title) or not missing(section.description)
        if (
            partial(section.title)
            or partial(section.description)
            or not (section.questions or informs)
        ):
            found.append(Problem(code="section_empty", section_id=section.id))
        for question in section.questions:
            codes: list[ProblemCode] = []
            if missing(question.text) or partial(question.hint):
                codes.append("question_text_missing")
            if question.type in CHOICE_TYPES:
                if len(question.options) < 2:
                    codes.append("too_few_options")
                if any(missing(option.text) for option in question.options):
                    codes.append("option_text_missing")
                elif any(
                    len({getattr(o.text, language).casefold() for o in question.options})
                    < len(question.options)
                    for language in content.languages
                ):
                    codes.append("options_repeat")
            found += [
                Problem(code=code, section_id=section.id, question_id=question.id) for code in codes
            ]
    return found


class Review(StrEnum):
    """Whether those who took a test get to see the correct answers."""

    AFTER_END = "AFTER_END"  # once nobody can take it any more
    NEVER = "NEVER"


class Marking(Input):
    """How answers are counted, by option id. Kept out of SurveyContent, which respondents see."""

    # Surveys: what choosing the option adds.
    points: dict[UUID, Annotated[int, Field(ge=0, le=1000)]] = Field(default_factory=dict)
    # Tests: the correct options of all questions.
    correct: set[UUID] = Field(default_factory=set)
    # Tests: a part of the point for some of several correct answers (ADR 0021).
    partial_credit: bool = False
    review: Review = Review.AFTER_END


def markable(type_: AssessmentType, content: SurveyContent) -> set[UUID]:
    """The options that may have points in a survey, or be correct in a test."""
    types = CHOICE_TYPES if type_ == AssessmentType.TEST else SCALE_TYPES
    return {
        option.id
        for section in content.sections
        for question in section.questions
        if question.type in types
        for option in question.options
    }


def marking_problems(
    type_: AssessmentType, content: SurveyContent, marking: Marking
) -> list[Problem]:
    found = []
    for section in content.sections:
        for question in section.questions:
            options = {option.id for option in question.options}
            code: ProblemCode | None = None
            if type_ == AssessmentType.TEST:
                correct = len(options & marking.correct)
                several = question.type == QuestionType.MULTIPLE_CHOICE
                if question.type not in CHOICE_TYPES:
                    code = "not_a_choice"
                elif correct < 2 if several else correct != 1:
                    code = "correct_missing"
            elif 0 < len(options & marking.points.keys()) < len(options):
                code = "points_incomplete"
            if code:
                found.append(Problem(code=code, section_id=section.id, question_id=question.id))
    return found


RowProblem = (
    ProblemCode
    | Literal[
        "formula",
        "date",
        "too_long",
        "option_gap",
        "type_unknown",
        "letters_unknown",
        "letters_cyrillic",
        "letters_empty",
        "answer_differs",
        "column_unused",
        "section_missing",
        "required_unknown",
        "answer_type_unknown",
        "text_has_options",
        "options_too_many",
        "options_not_all",
    ]
)


class RowState(StrEnum):
    """What becomes of one row of an Excel file."""

    NEW = "NEW"
    SIMILAR = "SIMILAR"  # new, but the same question has other answers already
    DUPLICATE = "DUPLICATE"  # skipped
    INVALID = "INVALID"  # nothing is imported until it is corrected


class ImportedRow(BaseModel):
    number: int
    text: Line
    options: list[Line]
    type: QuestionType
    required: bool
    section: Line | None  # if the category has such a column
    points: list[int]  # of the options, or empty
    correct: list[int]  # places of the correct options, in a test
    problems: list[RowProblem]
    state: RowState


class QuestionCheck(BaseModel):
    # Both come back with the confirmation: the same file, into the same draft.
    digest: str
    revision: int
    rows: list[ImportedRow]


class SurveyInput(Input):
    code: Code
    kind: SurveyKind
    anonymity_mode: AnonymityMode
    content: SurveyContent
    # Not given: stays as it is, less the options that are gone.
    marking: Marking | None = None
    # Not given: stays as it is.
    category_id: UUID | None = None


class SurveyCreate(SurveyInput):
    assessment_type: AssessmentType = AssessmentType.SURVEY


class CopyInput(Input):
    code: Code


class SurveyUpdate(SurveyInput):
    revision: int


class RevisionInput(Input):
    revision: int


class VersionSummary(Output):
    version_number: int
    created_at: datetime
    anonymity_mode: AnonymityMode


class VersionOut(VersionSummary):
    content: SurveyContent
    marking: Marking


class SurveySummary(Output):
    id: UUID
    code: str
    assessment_type: AssessmentType
    category_id: UUID | None
    category: CategoryOut | None
    kind: SurveyKind
    anonymity_mode: AnonymityMode
    status: SurveyStatus
    updated_at: datetime
    revision: int
    published_revision: int | None = Field(exclude=True)
    versions: list[VersionSummary]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def has_unpublished_changes(self) -> bool:
        return self.revision != self.published_revision


class SurveyListItem(SurveySummary):
    title: Line
    can_unpublish: bool


class SurveyOut(SurveySummary):
    content: Annotated[SurveyContent, Field(validation_alias="draft")]
    marking: Marking

    @computed_field  # type: ignore[prop-decorator]
    @property
    def problems(self) -> list[Problem]:
        """What still keeps this draft from being published."""
        return problems(self.content) + marking_problems(
            self.assessment_type, self.content, self.marking
        )


class QuestionsImported(BaseModel):
    survey: SurveyOut
    total: int
    imported: int
    skipped: int
