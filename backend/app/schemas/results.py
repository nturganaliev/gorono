"""What Gorono sees of the answers. `services/results.py` decides how much of it."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel

from app.models.enums import AnonymityMode, AssignmentStatus, Role
from app.schemas.assignment import Answers
from app.schemas.common import Input
from app.schemas.organization import PublicSchool
from app.schemas.survey import Line, QuestionType, SurveyContent


class Hidden(StrEnum):
    NOT_CLOSED = "NOT_CLOSED"
    TOO_FEW = "TOO_FEW"


class ResultsSummary(BaseModel):
    id: UUID
    survey_id: UUID
    code: str
    title: Line
    version_number: int
    anonymity_mode: AnonymityMode
    status: AssignmentStatus
    opens_at: datetime
    due_at: datetime | None
    recipients: int
    started: int
    submitted: int
    overdue: int
    # Whether this reader may see who answered what, and may narrow by school and role.
    detailed: bool
    hidden: Hidden | None


class OptionCount(BaseModel):
    text: Line
    count: int


class QuestionResults(BaseModel):
    id: UUID
    type: QuestionType
    text: Line
    answered: int
    options: list[OptionCount]
    # None: the reader may not see written answers. Otherwise the first ones, sorted.
    texts: list[str] | None


class Results(ResultsSummary):
    responses: int
    questions: list[QuestionResults]


class AnswerRow(BaseModel):
    id: UUID
    last_name: str
    first_name: str
    middle_name: str
    school: PublicSchool | None
    role: Role
    attempt_number: int
    submitted_at: datetime


class PersonAnswers(BaseModel):
    content: SurveyContent
    answers: Answers


class AnswersAccessInput(Input):
    allowed: bool


class ExportKind(StrEnum):
    SUMMARY = "summary"
    ANSWERS = "answers"


class ExportFormat(StrEnum):
    CSV = "csv"
    XLSX = "xlsx"
