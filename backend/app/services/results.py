"""Survey results for Gorono (ADR 0007).

Individual answers need the separate permission `can_view_answers`, and every look at them
is audited. Everyone else, and everyone for an anonymous survey, gets totals only: once the
assignment is closed for good, and from at least MIN_RESPONDENTS people. While answers still
arrive, comparing the totals with the list of who has answered would name the author.
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Select, and_, exists, func, select, tuple_
from sqlalchemy.orm import Session, joinedload

from app.core.errors import AppError
from app.core.pagination import PageParams, paginate
from app.core.security import now
from app.models import (
    AnonymousResponse,
    AssignmentRecipient,
    School,
    Survey,
    SurveyAssignment,
    SurveyResponse,
    SurveyVersion,
    User,
)
from app.models.enums import AnonymityMode, AssignmentStatus, Role
from app.repositories import schools
from app.schemas.common import Page
from app.schemas.organization import PublicSchool
from app.schemas.results import (
    AnswerRow,
    Hidden,
    OptionCount,
    PersonAnswers,
    QuestionResults,
    Results,
    ResultsSummary,
)
from app.schemas.survey import CHOICE_TYPES, Line, SurveyContent
from app.services import audit

MIN_RESPONDENTS = 5
SHOWN_TEXTS = 200

StoredAnswers = dict[str, Any]


@dataclass(frozen=True)
class Audience:
    """School and role as they were when the survey was assigned. The place is the school's."""

    school_id: UUID | None = None
    role: Role | None = None
    place_id: UUID | None = None

    @property
    def is_narrowed(self) -> bool:
        return bool(self.school_id or self.role or self.place_id)

    def conditions(self) -> list[ColumnElement[bool]]:
        found = []
        if self.school_id:
            found.append(AssignmentRecipient.school_id == self.school_id)
        if self.role:
            found.append(AssignmentRecipient.role == self.role)
        if self.place_id:
            found.append(AssignmentRecipient.school_id.in_(schools.ids_within(self.place_id)))
        return found


def _hidden(actor: User, assignment: SurveyAssignment, submitted: int) -> Hidden | None:
    if _sees_people(actor, assignment):
        return None
    if assignment.status != AssignmentStatus.CLOSED:
        return Hidden.NOT_CLOSED
    return Hidden.TOO_FEW if submitted < MIN_RESPONDENTS else None


def _summaries(
    session: Session, actor: User, audience: Audience, *conditions: ColumnElement[bool]
) -> list[ResultsSummary]:
    draft = exists().where(
        SurveyResponse.assignment_id == AssignmentRecipient.assignment_id,
        SurveyResponse.user_id == AssignmentRecipient.user_id,
        SurveyResponse.submitted_at.is_(None),
    )
    done = AssignmentRecipient.attempts_used > 0
    counts = (
        select(
            AssignmentRecipient.assignment_id,
            func.count().label("recipients"),
            func.count().filter(and_(~done, draft)).label("started"),
            func.count().filter(done).label("submitted"),
        )
        .where(*audience.conditions())
        .group_by(AssignmentRecipient.assignment_id)
        .subquery()
    )
    query = (
        select(
            SurveyAssignment, Survey.code, counts.c.recipients, counts.c.started, counts.c.submitted
        )
        .join(counts, counts.c.assignment_id == SurveyAssignment.id)
        .join(SurveyAssignment.version)
        .join(Survey, Survey.id == SurveyVersion.survey_id)
        .options(joinedload(SurveyAssignment.version))
        .where(*conditions)
        .order_by(SurveyAssignment.opens_at.desc(), SurveyAssignment.id)
    )
    return [
        ResultsSummary(
            id=a.id,
            survey_id=a.version.survey_id,
            code=code,
            title=Line.model_validate(a.version.content["title"]),
            version_number=a.version.version_number,
            anonymity_mode=a.version.anonymity_mode,
            status=a.status,
            opens_at=a.opens_at,
            due_at=a.due_at,
            recipients=recipients,
            started=started,
            submitted=submitted,
            overdue=recipients - submitted if a.due_at and a.due_at <= now() else 0,
            detailed=_sees_people(actor, a),
            hidden=_hidden(actor, a, submitted),
        )
        for a, code, recipients, started, submitted in session.execute(query)
    ]


def overview(
    session: Session,
    actor: User,
    audience: Audience,
    opened_from: datetime | None,
    opened_to: datetime | None,
) -> list[ResultsSummary]:
    conditions = [SurveyAssignment.opens_at <= now()]
    if opened_from:
        conditions.append(SurveyAssignment.opens_at >= opened_from)
    if opened_to:
        conditions.append(SurveyAssignment.opens_at <= opened_to)
    return _summaries(session, actor, audience, *conditions)


def _assignment(session: Session, assignment_id: UUID) -> SurveyAssignment:
    assignment = session.get(SurveyAssignment, assignment_id)
    if not assignment:
        raise AppError(404, "not_found", "Assignment not found")
    return assignment


def _sees_people(actor: User, assignment: SurveyAssignment) -> bool:
    return bool(
        assignment.version.anonymity_mode == AnonymityMode.IDENTIFIED
        and actor.membership
        and actor.membership.can_view_answers
    )


def _require_people(session: Session, actor: User, assignment_id: UUID) -> SurveyAssignment:
    assignment = _assignment(session, assignment_id)
    if not _sees_people(actor, assignment):
        raise AppError(403, "answers_restricted", "Individual answers are not available to you")
    return assignment


def _submitted(assignment_id: UUID, audience: Audience) -> Select[SurveyResponse]:
    return (
        select(SurveyResponse)
        .join(
            AssignmentRecipient,
            and_(
                AssignmentRecipient.assignment_id == SurveyResponse.assignment_id,
                AssignmentRecipient.user_id == SurveyResponse.user_id,
            ),
        )
        .where(
            SurveyResponse.assignment_id == assignment_id,
            SurveyResponse.submitted_at.is_not(None),  # a draft is nobody else's business
            *audience.conditions(),
        )
    )


def _answers(
    session: Session, assignment: SurveyAssignment, audience: Audience
) -> Sequence[StoredAnswers]:
    if assignment.version.anonymity_mode == AnonymityMode.ANONYMOUS:
        return session.scalars(
            select(AnonymousResponse.answers).where(
                AnonymousResponse.assignment_id == assignment.id
            )
        ).all()
    return session.scalars(
        _submitted(assignment.id, audience).with_only_columns(SurveyResponse.answers)
    ).all()


def _count(
    content: SurveyContent, responses: Iterable[StoredAnswers], *, texts: bool
) -> list[QuestionResults]:
    given: dict[str, list[Any]] = {}
    for response in responses:
        for question_id, value in response.items():
            given.setdefault(question_id, []).append(value)
    found = []
    for question in (q for section in content.sections for q in section.questions):
        values = given.get(str(question.id), [])
        is_choice = question.type in CHOICE_TYPES
        chosen = Counter(
            option
            for value in (values if is_choice else [])
            for option in (value if isinstance(value, list) else [value])
        )
        written = None
        if not is_choice and texts:
            # Sorted per question. The order in the table would show who wrote first, and
            # would line up one person's answers to different questions.
            written = sorted(values, key=lambda value: (value.casefold(), value))
        found.append(
            QuestionResults(
                id=question.id,
                type=question.type,
                text=question.text,
                answered=len(values),
                options=[
                    OptionCount(text=option.text, count=chosen[str(option.id)])
                    for option in question.options
                ],
                texts=written,
            )
        )
    return found


def results(
    session: Session, actor: User, assignment_id: UUID, audience: Audience
) -> tuple[SurveyContent, Results]:
    """Everything this reader may see. Callers audit it when `detailed` is set."""
    assignment = _assignment(session, assignment_id)
    detailed = _sees_people(actor, assignment)
    if audience.is_narrowed and not detailed:
        # Subtracting one group from another would get around MIN_RESPONDENTS.
        raise AppError(403, "answers_restricted", "These results cannot be narrowed")
    found = _summaries(session, actor, audience, SurveyAssignment.id == assignment_id)
    summary = next(iter(found), None)
    if not summary:
        raise AppError(404, "no_recipients", "Nobody here received this survey")
    content = SurveyContent.model_validate(assignment.version.content)
    is_anonymous = assignment.version.anonymity_mode == AnonymityMode.ANONYMOUS
    responses = [] if summary.hidden else _answers(session, assignment, audience)
    return content, Results(
        **summary.__dict__,
        responses=len(responses),
        questions=[]
        if summary.hidden
        else _count(content, responses, texts=detailed or is_anonymous),
    )


def view(session: Session, actor: User, assignment_id: UUID, audience: Audience) -> Results:
    _, found = results(session, actor, assignment_id, audience)
    if found.detailed:
        audit.record(session, "results.viewed", "assignment", assignment_id, actor=actor.id)
        session.commit()
    for question in found.questions:
        question.texts = question.texts and question.texts[:SHOWN_TEXTS]
    return found


def _describe(session: Session, rows: Sequence[SurveyResponse]) -> list[AnswerRow]:
    keys = [(row.assignment_id, row.user_id) for row in rows]
    query = (
        select(User, AssignmentRecipient.role, School)
        .join(AssignmentRecipient, AssignmentRecipient.user_id == User.id)
        .outerjoin(School, School.id == AssignmentRecipient.school_id)
        .where(tuple_(AssignmentRecipient.assignment_id, AssignmentRecipient.user_id).in_(keys))
    )
    people = {user.id: (user, role, school) for user, role, school in session.execute(query)}
    found = []
    for row in rows:
        user, role, school = people[row.user_id]
        found.append(
            AnswerRow(
                id=row.id,
                last_name=user.last_name,
                first_name=user.first_name,
                middle_name=user.middle_name,
                school=PublicSchool.model_validate(school) if school else None,
                role=role,
                attempt_number=row.attempt_number,
                submitted_at=row.submitted_at,
            )
        )
    return found


def list_answers(
    session: Session,
    actor: User,
    assignment_id: UUID,
    audience: Audience,
    pages: PageParams,
) -> Page[AnswerRow]:
    _require_people(session, actor, assignment_id)
    query = _submitted(assignment_id, audience)
    rows, total, page = paginate(session, query, SurveyResponse, pages)
    return Page(items=_describe(session, rows), total=total, page=page)


def one_answer(
    session: Session, actor: User, assignment_id: UUID, response_id: UUID
) -> PersonAnswers:
    assignment = _require_people(session, actor, assignment_id)
    query = _submitted(assignment_id, Audience()).where(SurveyResponse.id == response_id)
    response = session.scalars(query).one_or_none()
    if not response:
        raise AppError(404, "not_found", "Answer not found")
    found = PersonAnswers.model_validate(
        {"content": assignment.version.content, "answers": response.answers}
    )
    audit.record(
        session,
        "results.answer_viewed",
        "assignment",
        assignment_id,
        actor=actor.id,
        user_id=str(response.user_id),
    )
    session.commit()
    return found


def all_answers(
    session: Session, actor: User, assignment_id: UUID, audience: Audience
) -> tuple[SurveyContent, list[tuple[AnswerRow, StoredAnswers]]]:
    assignment = _require_people(session, actor, assignment_id)
    query = _submitted(assignment_id, audience).order_by(SurveyResponse.submitted_at)
    rows = session.scalars(query).all()
    content = SurveyContent.model_validate(assignment.version.content)
    pairs = zip(_describe(session, rows), (row.answers for row in rows), strict=True)
    return content, list(pairs)
