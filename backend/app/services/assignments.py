"""Who must answer which survey version, and until when."""

import secrets
from collections.abc import Collection
from datetime import datetime
from uuid import UUID

from sqlalchemy import ColumnElement, Select, and_, exists, false, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased, joinedload

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import now
from app.models import (
    AssignmentRecipient,
    AssignmentTarget,
    School,
    SchoolMembership,
    Survey,
    SurveyAssignment,
    SurveyVersion,
    User,
)
from app.models.enums import (
    AssessmentType,
    AssignmentChannel,
    AssignmentStatus,
    MembershipStatus,
    Role,
    SurveyKind,
    SurveyStatus,
    UserStatus,
)
from app.repositories import public_answers
from app.schemas.assignment import (
    AssignmentInput,
    AssignmentOut,
    AssignmentUpdate,
    AudienceInput,
    PublicLinkInput,
    TargetOut,
)
from app.services import audit
from app.services.responses import is_over

AUDIENCE_LOCK = 4_001


def lock_audience(session: Session) -> None:
    """Assigning a survey and approving a person wait for each other, so nobody is missed.

    Take it before locking any user, or the two can deadlock.
    """
    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": AUDIENCE_LOCK})


def _audience(
    survey: Survey, schools: Collection[UUID], roles: Collection[Role], people: Collection[UUID]
) -> Select[UUID, UUID | None, Role]:
    group: ColumnElement[bool] = false()
    if schools or roles:
        group = and_(
            *([SchoolMembership.school_id.in_(schools)] if schools else []),
            *([SchoolMembership.role.in_(roles)] if roles else []),
        )
    query = (
        select(SchoolMembership.user_id, SchoolMembership.school_id, SchoolMembership.role)
        .join(User, User.id == SchoolMembership.user_id)
        .where(
            User.status == UserStatus.ACTIVE,
            SchoolMembership.status == MembershipStatus.ACTIVE,
            SchoolMembership.role != Role.GORONO_ADMIN,
            or_(group, SchoolMembership.user_id.in_(people)),
        )
    )
    if survey.kind == SurveyKind.PERMANENT:
        # Answered once, ever: skip whoever has answered it or still has it to answer.
        earlier, assignment = aliased(AssignmentRecipient), aliased(SurveyAssignment)
        query = query.where(
            ~exists()
            .where(earlier.user_id == SchoolMembership.user_id)
            .where(assignment.id == earlier.assignment_id)
            .where(assignment.survey_version_id == SurveyVersion.id)
            .where(SurveyVersion.survey_id == survey.id)
            .where(or_(earlier.attempts_used > 0, assignment.status != AssignmentStatus.CLOSED))
        )
    return query


def _enrol(
    session: Session, assignment: SurveyAssignment, survey: Survey, user_id: UUID | None = None
) -> None:
    targets = assignment.targets
    query = _audience(
        survey,
        [t.school_id for t in targets if t.school_id],
        [t.role for t in targets if t.role],
        [t.user_id for t in targets if t.user_id],
    )
    if user_id:
        query = query.where(SchoolMembership.user_id == user_id)
    rows = [
        {"assignment_id": assignment.id, "user_id": user, "school_id": school, "role": role}
        for user, school, role in session.execute(query)
    ]
    if rows:
        session.execute(insert(AssignmentRecipient).on_conflict_do_nothing(), rows)


def enrol_user(session: Session, user_id: UUID) -> None:
    """Give a newly approved or moved person the open surveys meant for them."""
    query = (
        select(SurveyAssignment, Survey)
        .join(SurveyVersion, SurveyVersion.id == SurveyAssignment.survey_version_id)
        .join(Survey, Survey.id == SurveyVersion.survey_id)
        .where(
            SurveyAssignment.status != AssignmentStatus.CLOSED,
            or_(SurveyAssignment.due_at.is_(None), SurveyAssignment.due_at > now()),
        )
        .order_by(SurveyAssignment.created_at)
    )
    for assignment, survey in session.execute(query).all():
        _enrol(session, assignment, survey, user_id)


def _checked_survey(session: Session, data: AudienceInput) -> Survey:
    survey = session.get(Survey, data.survey_id)
    if not survey:
        raise AppError(404, "not_found", "Survey not found")
    schools = session.scalar(
        select(func.count()).select_from(School).where(School.id.in_(data.school_ids))
    )
    people = session.scalar(
        select(func.count())
        .select_from(User)
        .join(SchoolMembership, SchoolMembership.user_id == User.id)
        .where(
            User.id.in_(data.user_ids),
            User.status == UserStatus.ACTIVE,
            SchoolMembership.status == MembershipStatus.ACTIVE,
            SchoolMembership.role != Role.GORONO_ADMIN,
        )
    )
    if schools != len(data.school_ids) or people != len(data.user_ids):
        raise AppError(422, "audience_unavailable", "A chosen school or person is unavailable")
    return survey


def audience_size(session: Session, data: AudienceInput) -> int:
    query = _audience(
        _checked_survey(session, data), data.school_ids, data.roles, data.user_ids
    ).subquery()
    return session.scalar(select(func.count()).select_from(query)) or 0


def _dates(opens_at: datetime | None, due_at: datetime) -> tuple[datetime, datetime]:
    opens_at = opens_at or now()
    if due_at <= max(opens_at, now()):
        raise AppError(422, "due_date_invalid", "The due date must be later than the start")
    return opens_at, due_at


def create(session: Session, actor: User, data: AssignmentInput) -> AssignmentOut:
    lock_audience(session)
    survey = _checked_survey(session, data)
    if survey.status != SurveyStatus.PUBLISHED:
        raise AppError(409, "survey_not_published", "Publish the survey first")
    if survey.kind == SurveyKind.PERMANENT and data.max_attempts != 1:
        raise AppError(422, "permanent_once", "A permanent survey has one attempt")
    opens_at, due_at = _dates(data.opens_at, data.due_at)
    assignment = SurveyAssignment(
        survey_version_id=survey.versions[0].id,
        opens_at=opens_at,
        due_at=due_at,
        max_attempts=data.max_attempts,
        created_by=actor.id,
        targets=[
            *(AssignmentTarget(school_id=id_) for id_ in data.school_ids),
            *(AssignmentTarget(role=role) for role in data.roles),
            *(AssignmentTarget(user_id=id_) for id_ in data.user_ids),
        ],
    )
    session.add(assignment)
    session.flush()
    _enrol(session, assignment, survey)
    audit.record(session, "assignment.created", "assignment", assignment.id, actor=actor.id)
    session.commit()
    return _describe(session, [assignment])[0]


def create_public(session: Session, actor: User, data: PublicLinkInput) -> AssignmentOut:
    """A link through which anybody may answer. Named or not, as the survey itself says."""
    lock_audience(session)  # the survey does not go back to a draft meanwhile
    survey = session.get(Survey, data.survey_id)
    if not survey:
        raise AppError(404, "not_found", "Survey not found")
    if survey.status != SurveyStatus.PUBLISHED:
        raise AppError(409, "survey_not_published", "Publish the survey first")
    if survey.assessment_type == AssessmentType.TEST:
        raise AppError(422, "test_not_public", "A test needs an account")
    opens_at, due_at = _dates(data.opens_at, data.due_at)
    assignment = SurveyAssignment(
        survey_version_id=survey.versions[0].id,
        opens_at=opens_at,
        due_at=due_at,
        max_attempts=1 if data.once else None,
        channel=AssignmentChannel.PUBLIC,
        public_code=secrets.token_urlsafe(24),
        response_limit=data.response_limit,
        created_by=actor.id,
    )
    session.add(assignment)
    session.flush()
    audit.record(
        session,
        "assignment.created",
        "assignment",
        assignment.id,
        actor=actor.id,
        channel=assignment.channel,
    )
    session.commit()
    return _describe(session, [assignment])[0]


def update(
    session: Session, actor: User, assignment_id: UUID, data: AssignmentUpdate
) -> AssignmentOut:
    assignment = session.get(SurveyAssignment, assignment_id, with_for_update=True)
    if not assignment:
        raise AppError(404, "not_found", "Assignment not found")
    if assignment.status == AssignmentStatus.CLOSED:
        raise AppError(409, "assignment_closed", "A closed assignment cannot change")
    opens_at, due_at = data.opens_at or assignment.opens_at, data.due_at or assignment.due_at
    limit = assignment.response_limit
    if "response_limit" in data.model_fields_set and assignment.public_code:
        limit = data.response_limit
    wanted = {
        "status": data.status,
        "opens_at": opens_at,
        "due_at": due_at,
        "response_limit": limit,
    }
    changed = [name for name, value in wanted.items() if getattr(assignment, name) != value]
    if "opens_at" in changed and assignment.opens_at <= now():
        raise AppError(409, "assignment_started", "People already have this survey")
    if (
        "due_at" in changed
        and is_over(assignment)
        and assignment.version.survey.assessment_type == AssessmentType.TEST
    ):
        # People may have seen the correct answers already.
        raise AppError(409, "test_over", "A finished test does not open again")
    if {"opens_at", "due_at"} & set(changed) and due_at and due_at <= max(opens_at, now()):
        raise AppError(422, "due_date_invalid", "The due date must be later than the start")
    if changed:
        assignment.status = data.status
        assignment.opens_at = opens_at
        assignment.due_at = due_at
        assignment.response_limit = limit
        audit.record(
            session,
            "assignment.updated",
            "assignment",
            assignment.id,
            actor=actor.id,
            fields=changed,
            status=data.status,
        )
        session.commit()
    return _describe(session, [assignment])[0]


def list_for_survey(session: Session, survey_id: UUID) -> list[AssignmentOut]:
    query = (
        select(SurveyAssignment)
        .join(SurveyAssignment.version)
        .options(joinedload(SurveyAssignment.version))
        .where(SurveyVersion.survey_id == survey_id)
        .order_by(SurveyAssignment.created_at.desc(), SurveyAssignment.id)
    )
    return _describe(session, list(session.scalars(query)))


def _describe(session: Session, assignments: list[SurveyAssignment]) -> list[AssignmentOut]:
    counts = {
        id_: (total, submitted)
        for id_, total, submitted in session.execute(
            select(
                AssignmentRecipient.assignment_id,
                func.count(),
                func.count().filter(AssignmentRecipient.attempts_used > 0),
            )
            .where(AssignmentRecipient.assignment_id.in_([a.id for a in assignments]))
            .group_by(AssignmentRecipient.assignment_id)
        )
    }
    public = public_answers.counts(session, [a.id for a in assignments])
    site = get_settings().app_base_url
    result = []
    for a in assignments:
        recipients, submitted = counts.get(a.id, (0, public.get(a.id, 0)))
        result.append(
            AssignmentOut(
                id=a.id,
                created_at=a.created_at,
                version_number=a.version.version_number,
                anonymity_mode=a.version.anonymity_mode,
                status=a.status,
                opens_at=a.opens_at,
                due_at=a.due_at,
                started=a.opens_at <= now(),
                ended=bool(a.due_at and a.due_at <= now()),
                max_attempts=a.max_attempts,
                channel=a.channel,
                public_url=f"{site}/s/{a.public_code}" if a.public_code else None,
                response_limit=a.response_limit,
                targets=[TargetOut.model_validate(target) for target in a.targets],
                recipients=recipients,
                submitted=submitted,
            )
        )
    return result
