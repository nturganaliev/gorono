"""What Gorono sees of the answers. `services/results.py` decides how much of it."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel

from app.models.enums import (
    AnonymityMode,
    AssessmentType,
    AssignmentChannel,
    AssignmentStatus,
    Role,
)
from app.schemas.assignment import Answers, Score
from app.schemas.common import Input
from app.schemas.organization import PlaceOut, PublicSchool
from app.schemas.survey import Line, QuestionType, Scale, SurveyContent


class Hidden(StrEnum):
    NOT_CLOSED = "NOT_CLOSED"
    TOO_FEW = "TOO_FEW"


class ResultsSummary(BaseModel):
    id: UUID
    survey_id: UUID
    code: str
    title: Line
    version_number: int
    assessment_type: AssessmentType
    anonymity_mode: AnonymityMode
    channel: AssignmentChannel
    status: AssignmentStatus
    opens_at: datetime
    due_at: datetime | None
    recipients: int  # none for a public link: nobody was expected
    started: int
    submitted: int
    overdue: int
    # Whether this reader may see who answered what, and may narrow by school and role.
    detailed: bool
    hidden: Hidden | None


class Average(BaseModel):
    responses: int  # those with a percentage
    points: float
    maximum: float
    percent: float


class OptionCount(BaseModel):
    id: UUID
    text: Line
    count: int
    points: int | None = None
    correct: bool | None = None  # only in a test


class Share(BaseModel):
    answered: int
    count: int  # of them, for one of the leading options


class QuestionResults(BaseModel):
    id: UUID
    type: QuestionType
    text: Line
    answered: int
    options: list[OptionCount]
    # None: the reader may not see written answers. Otherwise the first ones, sorted.
    texts: list[str] | None
    scale: Scale | None
    # The options whose share speaks for the question: the good ones of a scale, otherwise
    # the most frequent one. In a test, the correct ones. Empty for
    # written answers and while nobody has answered.
    leading: list[UUID]
    average_points: float | None = None  # in a survey, of those who answered; None: no points
    maximum_points: int | None = None
    right: Share | None = None  # in a test: who chose exactly the correct options, of everybody
    before: Share | None = None  # in the earlier survey, if it had the same question


class DistrictResults(BaseModel):
    place: PlaceOut
    responses: int
    shares: dict[UUID, Share]  # by question, for those with leading options


class EarlierSurvey(BaseModel):
    id: UUID
    title: Line
    opened_at: datetime


class Results(ResultsSummary):
    responses: int
    questions: list[QuestionResults]
    average: Average | None = None  # None: no points, or the results are hidden
    districts: list[DistrictResults] = []  # only for a reader who may narrow the results
    earlier: list[EarlierSurvey] = []  # with some of the same questions, the latest first
    compared_with: UUID | None = None


class AnswerRow(BaseModel):
    id: UUID
    last_name: str  # the whole name if it was typed on a public page
    first_name: str
    middle_name: str
    school: PublicSchool | None
    role: Role | None  # None: through a public link, so the name is not verified
    attempt_number: int
    submitted_at: datetime
    score: Score | None = None  # None: the survey has no points
    # Of several attempts at a test only the best one counts. None: there can be only one.
    counted: bool | None = None


class PersonAnswers(BaseModel):
    content: SurveyContent
    answers: Answers
    score: Score | None
    correct: list[UUID] | None  # only for a test


class AnswersAccessInput(Input):
    allowed: bool


class ExportKind(StrEnum):
    SUMMARY = "summary"
    ANSWERS = "answers"


class ExportFormat(StrEnum):
    CSV = "csv"
    XLSX = "xlsx"
