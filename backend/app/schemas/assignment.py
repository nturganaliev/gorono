from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from app.models.enums import (
    AnonymityMode,
    AssessmentType,
    AssignmentChannel,
    AssignmentStatus,
    Progress,
    Role,
)
from app.schemas.common import Input, Output
from app.schemas.organization import RespondentRole
from app.schemas.survey import Line, SurveyContent


class AudienceInput(Input):
    """Everyone in the chosen schools who has a chosen role, plus the named people."""

    survey_id: UUID
    school_ids: set[UUID] = Field(default_factory=set, max_length=1000)
    roles: set[RespondentRole] = Field(default_factory=set)
    user_ids: set[UUID] = Field(default_factory=set, max_length=1000)

    @model_validator(mode="after")
    def not_empty(self) -> "AudienceInput":
        if not (self.school_ids or self.roles or self.user_ids):
            raise ValueError("Choose at least one school, role or person")
        return self


class AudienceSize(BaseModel):
    recipients: int


class AssignmentInput(AudienceInput):
    opens_at: AwareDatetime | None = None  # now
    due_at: AwareDatetime
    max_attempts: Annotated[int, Field(ge=1, le=1000)] | None = 1


ResponseLimit = Annotated[int, Field(ge=1, le=1_000_000)] | None


class PublicLinkInput(Input):
    survey_id: UUID
    opens_at: AwareDatetime | None = None  # now
    due_at: AwareDatetime
    once: bool = True  # one answer from one device, as far as the page can tell
    response_limit: ResponseLimit = None


class AssignmentUpdate(Input):
    status: AssignmentStatus
    # Left out: stays as it is.
    opens_at: AwareDatetime | None = None
    due_at: AwareDatetime | None = None
    # Only for a public link. Null: no limit.
    response_limit: ResponseLimit = None


class TargetOut(Output):
    school_id: UUID | None
    role: Role | None
    user_id: UUID | None


class AssignmentOut(Output):
    id: UUID
    created_at: datetime
    version_number: int
    anonymity_mode: AnonymityMode
    status: AssignmentStatus
    opens_at: datetime
    due_at: datetime | None
    started: bool
    ended: bool
    max_attempts: int | None
    channel: AssignmentChannel
    public_url: str | None
    response_limit: int | None
    targets: list[TargetOut]
    recipients: int
    submitted: int


class MyAssignment(BaseModel):
    id: UUID
    title: Line
    assessment_type: AssessmentType
    anonymity_mode: AnonymityMode
    status: AssignmentStatus
    due_at: datetime | None
    max_attempts: int | None
    attempts_used: int
    progress: Progress
    can_answer: bool


Answers = dict[UUID, str | list[UUID]]


class Score(BaseModel):
    """What one person's answer has earned."""

    points: int | float  # whole, unless a test gives a part of a point
    maximum: int  # in a survey, for the questions they answered
    percent: float | None  # None: no answered question has points


class SubmittedResponse(BaseModel):
    attempt_number: int
    submitted_at: datetime
    score: Score | None = None  # only for a test, once it can no longer help the next attempt


class ResponseOut(BaseModel):
    content: SurveyContent  # with the options in the order of that attempt
    answers: Answers
    score: Score | None = None
    correct: list[UUID] | None = None  # only while the review of a test is open


class ReviewState(StrEnum):
    OPEN = "OPEN"
    LATER = "LATER"
    NEVER = "NEVER"


class MyAssignmentDetail(MyAssignment):
    content: SurveyContent
    draft: Answers
    # Counted here and not on the computer of the person, whose clock may be wrong.
    seconds_left: int | None  # until the end; None: no end
    grace_seconds: int  # how long after the end a started answer is still accepted
    responses: list[SubmittedResponse]
    review: ReviewState | None  # of the correct answers; None: not a test


class AnswersInput(Input):
    # The attempt being answered, so a repeated request cannot use up another one.
    attempt: int
    answers: Answers


class AnswerProblem(BaseModel):
    question_id: UUID
    code: Literal["required", "invalid"]
