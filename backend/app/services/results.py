"""Survey results for Gorono (ADR 0007).

Individual answers need the separate permission `can_view_answers`, and every look at them
is audited. Everyone else, and everyone for an anonymous survey, gets totals only: once the
assignment is closed for good, and from at least MIN_RESPONDENTS people. While answers still
arrive, comparing the totals with the list of who has answered would name the author.
"""

from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Select, and_, case, exists, func, or_, select, tuple_
from sqlalchemy.orm import Session, joinedload

from app.core.errors import AppError
from app.core.pagination import PageParams, paginate
from app.core.security import now
from app.models import (
    AnonymousResponse,
    AssignmentRecipient,
    PublicResponse,
    School,
    Survey,
    SurveyAssignment,
    SurveyResponse,
    SurveyVersion,
    User,
)
from app.models.enums import (
    AnonymityMode,
    AssessmentType,
    AssignmentChannel,
    AssignmentStatus,
    Role,
)
from app.repositories import public_answers, schools
from app.schemas.common import Page
from app.schemas.organization import PlaceOut, PublicSchool
from app.schemas.results import (
    AnswerRow,
    DistrictResults,
    EarlierSurvey,
    Hidden,
    OptionCount,
    PersonAnswers,
    QuestionResults,
    Results,
    ResultsSummary,
    Share,
)
from app.schemas.survey import (
    CHOICE_TYPES,
    Line,
    Marking,
    Question,
    QuestionType,
    Scale,
    SurveyContent,
)
from app.services import audit
from app.services.dashboards import districts
from app.services.option_order import arranged
from app.services.responses import GRACE
from app.services.scoring import Scoring, TestScoring, scoring_of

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
    # Whoever answers through a public link has no school or position to narrow by.
    received = counts.c.assignment_id.is_not(None)
    listed = received if audience.is_narrowed else or_(received, public_answers.IS_PUBLIC)
    submitted = case(
        (public_answers.IS_PUBLIC, public_answers.answer_count()), else_=counts.c.submitted
    )
    query = (
        select(
            SurveyAssignment,
            Survey.code,
            Survey.assessment_type,
            func.coalesce(counts.c.recipients, 0),
            func.coalesce(counts.c.started, 0),
            submitted,
        )
        .outerjoin(counts, counts.c.assignment_id == SurveyAssignment.id)
        .join(SurveyAssignment.version)
        .join(Survey, Survey.id == SurveyVersion.survey_id)
        .options(joinedload(SurveyAssignment.version))
        .where(listed, *conditions)
        .order_by(SurveyAssignment.opens_at.desc(), SurveyAssignment.id)
    )
    return [
        ResultsSummary(
            id=a.id,
            survey_id=a.version.survey_id,
            code=code,
            title=Line.model_validate(a.version.content["title"]),
            version_number=a.version.version_number,
            assessment_type=type_,
            anonymity_mode=a.version.anonymity_mode,
            channel=a.channel,
            status=a.status,
            opens_at=a.opens_at,
            due_at=a.due_at,
            recipients=recipients,
            started=started,
            submitted=submitted,
            overdue=recipients - submitted if recipients and a.due_at and a.due_at <= now() else 0,
            detailed=_sees_people(actor, a),
            hidden=_hidden(actor, a, submitted),
        )
        for a, code, type_, recipients, started, submitted in session.execute(query)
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


def _not_narrowed(audience: Audience) -> None:
    if audience.is_narrowed:
        raise AppError(404, "no_recipients", "A public link has no schools or positions")


def _require_people(session: Session, actor: User, assignment_id: UUID) -> SurveyAssignment:
    assignment = _assignment(session, assignment_id)
    if not _sees_people(actor, assignment):
        raise AppError(403, "answers_restricted", "Individual answers are not available to you")
    return assignment


def _is_public(assignment: SurveyAssignment) -> bool:
    return assignment.channel == AssignmentChannel.PUBLIC


def _through_link(assignment_id: UUID) -> Select[PublicResponse]:
    return select(PublicResponse).where(PublicResponse.assignment_id == assignment_id)


def _submitted(
    assignment_id: UUID, audience: Audience, only: set[UUID] | None = None
) -> Select[SurveyResponse]:
    query = (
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
    return query if only is None else query.where(SurveyResponse.id.in_(only))


def _best(session: Session, assignment: SurveyAssignment) -> set[UUID] | None:
    """The attempt that counts for each person who took a test. None: every answer counts."""
    scoring = _scoring(assignment)
    if not isinstance(scoring, TestScoring) or assignment.max_attempts == 1:
        return None
    query = _submitted(assignment.id, Audience()).order_by(SurveyResponse.attempt_number)
    best: dict[UUID, tuple[Fraction, UUID]] = {}
    for response in session.scalars(query):
        points = scoring.total(response.answers)
        if response.user_id not in best or points > best[response.user_id][0]:
            best[response.user_id] = (points, response.id)
    return {id_ for _, id_ in best.values()}


def _answers(
    session: Session, assignment: SurveyAssignment, audience: Audience
) -> Sequence[StoredAnswers]:
    if assignment.version.anonymity_mode == AnonymityMode.ANONYMOUS:
        return session.scalars(
            select(AnonymousResponse.answers).where(
                AnonymousResponse.assignment_id == assignment.id
            )
        ).all()
    if _is_public(assignment):
        return session.scalars(
            select(PublicResponse.answers).where(PublicResponse.assignment_id == assignment.id)
        ).all()
    return session.scalars(
        _submitted(assignment.id, audience, _best(session, assignment)).with_only_columns(
            SurveyResponse.answers
        )
    ).all()


def _questions(content: SurveyContent) -> list[Question]:
    return [question for section in content.sections for question in section.questions]


def _scoring(assignment: SurveyAssignment) -> Scoring:
    version = assignment.version
    return scoring_of(
        version.survey.assessment_type,
        SurveyContent.model_validate(version.content),
        Marking.model_validate(version.marking),
    )


def _scales(session: Session, assignment: SurveyAssignment) -> dict[UUID, Scale | None]:
    """The draft may say it later: a published version can no longer change."""
    survey = assignment.version.survey
    if survey.assessment_type == AssessmentType.TEST:
        return {}  # the correct answers say which ones are good
    found = {
        question.id: question.scale
        for question in _questions(SurveyContent.model_validate(assignment.version.content))
    }
    for question in _questions(SurveyContent.model_validate(survey.draft)):
        if question.id in found:
            found[question.id] = question.scale
    return found


def _leading(options: Sequence[OptionCount], scale: Scale | None) -> list[UUID]:
    if scale:
        # The better half. The middle one of an odd number is neither good nor bad.
        half = len(options) // 2
        best = options[:half] if scale == Scale.BEST_FIRST else options[len(options) - half :]
        return [option.id for option in best]
    most = max(options, key=lambda option: option.count, default=None)
    return [most.id] if most and most.count else []


def _average_points(
    question_id: UUID, responses: Sequence[StoredAnswers], scoring: Scoring
) -> float | None:
    if question_id not in scoring.maximums:
        return None
    given = [scoring.earned(question_id, response) for response in responses]
    counted = [points for points in given if points is not None]
    return round(float(sum(counted) / len(counted)), 2) if counted else None


def _right(responses: Sequence[StoredAnswers], question_id: UUID, scoring: Scoring) -> Share | None:
    if not isinstance(scoring, TestScoring):
        return None
    return Share(
        answered=len(responses),
        count=sum(scoring.earned(question_id, response) == 1 for response in responses),
    )


def _count(
    content: SurveyContent,
    responses: Sequence[StoredAnswers],
    scales: dict[UUID, Scale | None],
    scoring: Scoring,
    *,
    texts: bool,
) -> list[QuestionResults]:
    given: dict[str, list[Any]] = {}
    for response in responses:
        for question_id, value in response.items():
            given.setdefault(question_id, []).append(value)
    found = []
    correct = scoring.correct if isinstance(scoring, TestScoring) else None
    for question in _questions(content):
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
        maximum = scoring.maximums.get(question.id)
        options = [
            OptionCount(
                id=option.id,
                text=option.text,
                count=chosen[str(option.id)],
                points=scoring.points.get(option.id) if maximum else None,
                correct=str(option.id) in correct[question.id] if correct else None,
            )
            for option in question.options
        ]
        scale = scales.get(question.id)
        found.append(
            QuestionResults(
                id=question.id,
                type=question.type,
                text=question.text,
                answered=len(values),
                options=options,
                texts=written,
                scale=scale,
                leading=[option.id for option in options if option.correct]
                if correct
                else _leading(options, scale),
                average_points=_average_points(question.id, responses, scoring),
                maximum_points=maximum,
                right=_right(responses, question.id, scoring),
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
    scoring = _scoring(assignment)
    return content, Results(
        **summary.__dict__,
        responses=len(responses),
        average=scoring.average(responses),
        questions=[]
        if summary.hidden
        else _count(
            content,
            responses,
            _scales(session, assignment),
            scoring,
            texts=detailed or is_anonymous,
        ),
    )


def _share(answers: Sequence[StoredAnswers], question: QuestionResults, scoring: Scoring) -> Share:
    right = _right(answers, question.id, scoring)
    if right:
        return right
    leading = {str(id_) for id_ in question.leading}
    given = [answer[str(question.id)] for answer in answers if str(question.id) in answer]
    return Share(
        answered=len(given),
        count=sum(
            not leading.isdisjoint(value if isinstance(value, list) else [value]) for value in given
        ),
    )


def _by_district(
    session: Session, assignment: SurveyAssignment, audience: Audience, found: Results
) -> list[DistrictResults]:
    district_of = districts(session)
    rows = session.execute(
        _submitted(assignment.id, audience, _best(session, assignment))
        .join(School, School.id == AssignmentRecipient.school_id)
        .with_only_columns(School.place_id, SurveyResponse.answers)
    )
    answers: defaultdict[UUID, list[StoredAnswers]] = defaultdict(list)
    for place_id, given in rows:
        if place_id:
            answers[district_of[place_id].id].append(given)
    scoring = _scoring(assignment)
    places = {place.id: place for place in district_of.values() if place.id in answers}
    return [
        DistrictResults(
            place=PlaceOut.model_validate(place),
            responses=len(answers[place.id]),
            shares={
                question.id: _share(answers[place.id], question, scoring)
                for question in found.questions
                if question.leading
            },
        )
        for place in sorted(places.values(), key=lambda place: place.name_ru)
    ]


def _comparable(content: SurveyContent) -> dict[UUID, tuple[bool, frozenset[UUID]]]:
    """What must be the same for two shares to mean the same."""
    return {
        question.id: (
            question.type == QuestionType.MULTIPLE_CHOICE,
            frozenset(option.id for option in question.options),
        )
        for question in _questions(content)
        if question.options
    }


def _compare(
    session: Session,
    actor: User,
    assignment: SurveyAssignment,
    audience: Audience,
    found: Results,
    compare_with: UUID | None,
) -> None:
    """Adds an earlier survey that asked some of the same questions.

    A copy of a survey and its new versions keep the ids of the questions. Only finished
    surveys count, and only those whose results this reader could open on their own.
    """
    ours = _comparable(SurveyContent.model_validate(assignment.version.content))
    finished = or_(
        SurveyAssignment.status == AssignmentStatus.CLOSED,
        # The last answers may still be on their way.
        SurveyAssignment.due_at <= now() - GRACE,
    )
    earlier = {}
    for summary in _summaries(
        session,
        actor,
        audience,
        SurveyAssignment.id != assignment.id,
        SurveyAssignment.opens_at < assignment.opens_at,
        finished,
    ):
        if summary.hidden or not summary.submitted:
            continue
        if audience.is_narrowed and not summary.detailed:
            continue
        other = _assignment(session, summary.id)
        theirs = _comparable(SurveyContent.model_validate(other.version.content))
        same = {id_ for id_, options in ours.items() if theirs.get(id_) == options}
        if same:
            earlier[summary.id] = (summary, other, same)
    found.earlier = [
        EarlierSurvey(id=id_, title=summary.title, opened_at=summary.opens_at)
        for id_, (summary, _, _) in earlier.items()
    ]
    chosen = earlier.get(compare_with) if compare_with else next(iter(earlier.values()), None)
    if not chosen:
        if compare_with:
            raise AppError(404, "not_found", "Nothing to compare with")
        return
    summary, other, same = chosen
    found.compared_with = other.id
    answers = _answers(session, other, audience)
    scoring = _scoring(assignment)
    for question in found.questions:
        if question.id in same and question.leading:
            share = _share(answers, question, scoring)
            question.before = share if share.answered else None
    if summary.detailed:
        audit.record(session, "results.viewed", "assignment", other.id, actor=actor.id)


def view(
    session: Session,
    actor: User,
    assignment_id: UUID,
    audience: Audience,
    compare_with: UUID | None = None,
) -> Results:
    _, found = results(session, actor, assignment_id, audience)
    if not found.hidden:
        assignment = _assignment(session, assignment_id)
        if found.detailed:
            found.districts = _by_district(session, assignment, audience, found)
        _compare(session, actor, assignment, audience, found, compare_with)
    if found.detailed:
        audit.record(session, "results.viewed", "assignment", assignment_id, actor=actor.id)
    session.commit()
    for question in found.questions:
        question.texts = question.texts and question.texts[:SHOWN_TEXTS]
    return found


def _describe(
    session: Session,
    rows: Sequence[SurveyResponse],
    scoring: Scoring,
    best: set[UUID] | None,
) -> list[AnswerRow]:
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
                score=scoring.of(row.answers) if scoring else None,
                counted=None if best is None else row.id in best,
            )
        )
    return found


def _describe_public(rows: Sequence[PublicResponse], scoring: Scoring) -> list[AnswerRow]:
    return [
        AnswerRow(
            id=row.id,
            last_name=row.full_name,
            first_name="",
            middle_name="",
            school=None,
            role=None,
            attempt_number=1,
            submitted_at=row.created_at,
            score=scoring.of(row.answers) if scoring else None,
        )
        for row in rows
    ]


def list_answers(
    session: Session,
    actor: User,
    assignment_id: UUID,
    audience: Audience,
    pages: PageParams,
) -> Page[AnswerRow]:
    assignment = _require_people(session, actor, assignment_id)
    scoring = _scoring(assignment)
    if _is_public(assignment):
        _not_narrowed(audience)
        given, total, page = paginate(session, _through_link(assignment_id), PublicResponse, pages)
        found = _describe_public(given, scoring)
    else:
        query = _submitted(assignment_id, audience)
        rows, total, page = paginate(session, query, SurveyResponse, pages)
        found = _describe(session, rows, scoring, _best(session, assignment))
    if scoring:  # without points the list only says who has answered
        audit.record(session, "results.scores_viewed", "assignment", assignment_id, actor=actor.id)
        session.commit()
    return Page(items=found, total=total, page=page)


def one_answer(
    session: Session, actor: User, assignment_id: UUID, response_id: UUID
) -> PersonAnswers:
    assignment = _require_people(session, actor, assignment_id)
    response: SurveyResponse | PublicResponse | None
    if _is_public(assignment):
        given = _through_link(assignment_id).where(PublicResponse.id == response_id)
        response = session.scalars(given).one_or_none()
    else:
        query = _submitted(assignment_id, Audience()).where(SurveyResponse.id == response_id)
        response = session.scalars(query).one_or_none()
    if not response:
        raise AppError(404, "not_found", "Answer not found")
    scoring = _scoring(assignment)
    found = PersonAnswers.model_validate(
        {
            "content": arranged(
                SurveyContent.model_validate(assignment.version.content), response.option_order
            ),
            "answers": response.answers,
            "score": scoring.of(response.answers) if scoring else None,
            "correct": [id_ for ids in scoring.correct.values() for id_ in ids]
            if isinstance(scoring, TestScoring)
            else None,
        }
    )
    whose: dict[str, Any] = (
        {"user_id": str(response.user_id)}
        if isinstance(response, SurveyResponse)
        else {"response_id": str(response.id)}
    )
    audit.record(
        session,
        "results.answer_viewed",
        "assignment",
        assignment_id,
        actor=actor.id,
        **whose,
    )
    session.commit()
    return found


def all_answers(
    session: Session, actor: User, assignment_id: UUID, audience: Audience
) -> tuple[SurveyContent, list[tuple[AnswerRow, StoredAnswers]]]:
    assignment = _require_people(session, actor, assignment_id)
    content, scoring = (
        SurveyContent.model_validate(assignment.version.content),
        _scoring(assignment),
    )
    if _is_public(assignment):
        _not_narrowed(audience)
        latest = _through_link(assignment_id).order_by(PublicResponse.created_at)
        given = session.scalars(latest).all()
        found, answers = _describe_public(given, scoring), [row.answers for row in given]
    else:
        query = _submitted(assignment_id, audience).order_by(SurveyResponse.submitted_at)
        rows = session.scalars(query).all()
        best = _best(session, assignment)
        found, answers = _describe(session, rows, scoring, best), [row.answers for row in rows]
    return content, list(zip(found, answers, strict=True))
