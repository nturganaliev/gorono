"""Survey drafts and their immutable published versions."""

from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import delete as delete_from
from sqlalchemy import exists, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import (
    AnonymousResponse,
    AssignmentRecipient,
    AssignmentTarget,
    EmailDelivery,
    Notification,
    PublicResponse,
    Survey,
    SurveyAssignment,
    SurveyResponse,
    SurveyVersion,
    User,
)
from app.models.enums import AnonymityMode, AssessmentType, SurveyStatus
from app.schemas.survey import (
    MAX_QUESTIONS,
    MAX_SECTIONS,
    Line,
    Marking,
    Question,
    Section,
    SurveyContent,
    SurveyCreate,
    SurveyInput,
    SurveyUpdate,
    markable,
    marking_problems,
    problems,
)
from app.services import assignments, audit, categories
from app.services.spreadsheet import key


def _record(
    session: Session, actor: User, survey: Survey, action: str, **details: int | str
) -> None:
    audit.record(session, action, "survey", survey.id, actor=actor.id, school_id=None, **details)


def _flush(session: Session) -> None:
    try:
        session.flush()
    except IntegrityError as exc:
        raise AppError(409, "survey_code_taken", "This survey code is in use") from exc


def _locked(session: Session, survey_id: UUID) -> Survey:
    survey = session.get(Survey, survey_id, with_for_update=True)
    if not survey:
        raise AppError(404, "not_found", "Survey not found")
    return survey


def editable(session: Session, survey_id: UUID, revision: int) -> Survey:
    survey = _locked(session, survey_id)
    if survey.status == SurveyStatus.ARCHIVED:
        raise AppError(409, "survey_archived", "Restore the survey first")
    if survey.revision != revision:
        raise AppError(409, "edit_conflict", "Someone else changed this survey")
    return survey


def _marking(type_: AssessmentType, data: SurveyInput, current: Marking) -> dict[str, Any]:
    """What to store. Surveys have no correct answers, tests no points for single options."""
    if type_ == AssessmentType.TEST and data.anonymity_mode == AnonymityMode.ANONYMOUS:
        raise AppError(422, "test_anonymous", "A test cannot be anonymous")
    allowed = markable(type_, data.content)
    if data.marking is None:
        marking = current.model_copy(
            update={
                "points": {id_: n for id_, n in current.points.items() if id_ in allowed},
                "correct": current.correct & allowed,
            }
        )
    else:
        marking = data.marking
        if type_ == AssessmentType.TEST:
            foreign = bool(marking.points)
        else:
            foreign = marking != Marking(points=marking.points)
        if foreign or not marking.points.keys() | marking.correct <= allowed:
            raise AppError(422, "marking_invalid", "The scores do not fit these questions")
    return marking.model_dump(mode="json", exclude_defaults=True)


def _refuse_category(type_: AssessmentType, data: SurveyInput) -> None:
    if type_ == AssessmentType.TEST and data.category_id:
        raise AppError(422, "test_category", "Only surveys have categories")


def create(session: Session, actor: User, data: SurveyCreate) -> Survey:
    _refuse_category(data.assessment_type, data)
    survey = Survey(
        category=categories.chosen(session, data.category_id),
        code=data.code,
        assessment_type=data.assessment_type,
        marking=_marking(data.assessment_type, data, Marking()),
        kind=data.kind,
        anonymity_mode=data.anonymity_mode,
        draft=data.content.model_dump(mode="json"),
        created_by=actor.id,
    )
    session.add(survey)
    _flush(session)
    _record(session, actor, survey, "survey.created")
    session.commit()
    return survey


def copy(session: Session, actor: User, survey_id: UUID, code: str) -> Survey:
    """A new draft with the same questions and settings; no versions, assignments or answers."""
    source = session.get(Survey, survey_id)
    if not source:
        raise AppError(404, "not_found", "Survey not found")
    survey = Survey(
        code=code,
        assessment_type=source.assessment_type,
        category_id=source.category_id,
        marking=source.marking,
        kind=source.kind,
        anonymity_mode=source.anonymity_mode,
        draft=source.draft,
        created_by=actor.id,
    )
    session.add(survey)
    _flush(session)
    _record(session, actor, survey, "survey.copied", source=str(source.id))
    session.commit()
    return survey


def update(session: Session, actor: User, survey_id: UUID, data: SurveyUpdate) -> Survey:
    survey = editable(session, survey_id, data.revision)
    survey.marking = _marking(survey.assessment_type, data, Marking.model_validate(survey.marking))
    _refuse_category(survey.assessment_type, data)
    if "category_id" in data.model_fields_set:
        survey.category = categories.chosen(session, data.category_id, survey.category)
    survey.code = data.code
    survey.kind = data.kind
    survey.anonymity_mode = data.anonymity_mode
    survey.draft = data.content.model_dump(mode="json")
    survey.revision += 1
    _flush(session)
    _record(session, actor, survey, "survey.updated", revision=survey.revision)
    session.commit()
    return survey


def add_questions(
    session: Session,
    actor: User,
    survey: Survey,
    questions: list[tuple[Line | None, Question]],
    marking: Marking,
) -> None:
    """Into the draft that `editable` has locked, each at the end of the section with its title.

    Without a title: at the end of the survey.
    """
    content = SurveyContent.model_validate(survey.draft)
    sections = content.sections

    def normal(title: Line) -> tuple[str, ...]:
        return tuple(key(getattr(title, language)) for language in content.languages)

    together: dict[tuple[str, ...] | None, tuple[Line | None, list[Question]]] = {}
    for title, question in questions:
        together.setdefault(normal(title) if title else None, (title, []))[1].append(question)
    for name, (title, added) in together.items():
        if title:
            target = next((s for s in reversed(sections) if normal(s.title) == name), None)
            if not target:
                # A new survey has one empty section, which must not stay behind.
                target = next((s for s in sections if s == Section(id=s.id)), None)
                if target:
                    target.title = title
        else:
            target = sections[-1] if sections else None
        if not target or len(target.questions) + len(added) > MAX_QUESTIONS:
            if len(sections) >= MAX_SECTIONS:
                raise AppError(422, "import_no_room", "The survey has too many sections")
            target = Section(id=uuid4(), title=title or Line())
            sections.append(target)
        target.questions += added
    old = Marking.model_validate(survey.marking)
    survey.draft = content.model_dump(mode="json")
    survey.marking = old.model_copy(
        update={"points": old.points | marking.points, "correct": old.correct | marking.correct}
    ).model_dump(mode="json", exclude_defaults=True)
    survey.revision += 1
    _record(session, actor, survey, "survey.questions_imported", count=len(questions))
    session.commit()


def publish(session: Session, actor: User, survey_id: UUID, revision: int) -> Survey:
    survey = editable(session, survey_id, revision)
    if survey.published_revision == survey.revision:
        raise AppError(409, "nothing_to_publish", "The latest changes are already published")
    content = SurveyContent.model_validate(survey.draft)
    found = problems(content) + marking_problems(
        survey.assessment_type, content, Marking.model_validate(survey.marking)
    )
    if found:
        raise AppError(
            422,
            "survey_incomplete",
            "The survey is not ready",
            details=[problem.model_dump(mode="json") for problem in found],
        )
    # The row lock on the survey makes this numbering safe.
    number = max((version.version_number for version in survey.versions), default=0) + 1
    session.add(
        SurveyVersion(
            survey_id=survey.id,
            version_number=number,
            anonymity_mode=survey.anonymity_mode,
            content=survey.draft,
            marking=survey.marking,
            published_by=actor.id,
        )
    )
    survey.status = SurveyStatus.PUBLISHED
    survey.published_revision = survey.revision
    _record(session, actor, survey, "survey.published", version=number)
    session.commit()
    return survey


def answered(session: Session, survey_id: UUID | None = None) -> set[UUID]:
    """Surveys, or this one if it is, that anybody has answered or started to answer."""
    public = (
        exists().where(PublicResponse.assignment_id == SurveyAssignment.id),
        exists().where(AnonymousResponse.assignment_id == SurveyAssignment.id),
    )
    started = exists().where(
        SurveyResponse.assignment_id == AssignmentRecipient.assignment_id,
        SurveyResponse.user_id == AssignmentRecipient.user_id,
    )
    query = (
        select(SurveyVersion.survey_id)
        .join(SurveyAssignment, SurveyAssignment.survey_version_id == SurveyVersion.id)
        .outerjoin(AssignmentRecipient, AssignmentRecipient.assignment_id == SurveyAssignment.id)
        .where(or_(AssignmentRecipient.attempts_used > 0, started, *public))
        .distinct()
    )
    if survey_id:
        query = query.where(SurveyVersion.survey_id == survey_id)
    return set(session.scalars(query))


def unpublish(session: Session, actor: User, survey_id: UUID) -> Survey:
    """Back to a draft, as if never published: only while nobody has answered (ADR 0004)."""
    assignments.lock_audience(session)  # nobody is assigned this survey meanwhile
    survey = _locked(session, survey_id)
    if not survey.versions:
        raise AppError(409, "survey_not_published", "The survey is a draft already")
    versions = select(SurveyVersion.id).where(SurveyVersion.survey_id == survey.id)
    # Anyone submitting an answer holds this lock, so theirs is counted below.
    sent = session.scalars(
        select(SurveyAssignment.id)
        .where(SurveyAssignment.survey_version_id.in_(versions))
        .order_by(SurveyAssignment.id)
        .with_for_update()
    ).all()
    if answered(session, survey.id):
        raise AppError(409, "survey_has_answers", "Somebody has already started to answer")
    for model in (Notification, EmailDelivery, AssignmentRecipient, AssignmentTarget):
        session.execute(delete_from(model).where(model.assignment_id.in_(sent)))
    session.execute(delete_from(SurveyAssignment).where(SurveyAssignment.id.in_(sent)))
    session.execute(delete_from(SurveyVersion).where(SurveyVersion.survey_id == survey.id))
    survey.status = SurveyStatus.DRAFT
    survey.published_revision = None
    _record(session, actor, survey, "survey.unpublished", assignments=len(sent))
    session.commit()
    return survey


def delete(session: Session, actor: User, survey_id: UUID) -> None:
    """Only a draft: a published survey has versions, assignments and maybe answers."""
    survey = _locked(session, survey_id)
    if survey.versions:
        raise AppError(409, "survey_published", "Return the survey to a draft first, or archive it")
    # The survey itself is gone, so its code is what the log can still show.
    _record(session, actor, survey, "survey.deleted", code=survey.code)
    session.delete(survey)
    session.commit()


def archive(session: Session, actor: User, survey_id: UUID) -> Survey:
    survey = _locked(session, survey_id)
    if survey.status != SurveyStatus.ARCHIVED:
        survey.status = SurveyStatus.ARCHIVED
        _record(session, actor, survey, "survey.archived")
        session.commit()
    return survey


def restore(session: Session, actor: User, survey_id: UUID) -> Survey:
    survey = _locked(session, survey_id)
    if survey.status == SurveyStatus.ARCHIVED:
        survey.status = SurveyStatus.PUBLISHED if survey.versions else SurveyStatus.DRAFT
        _record(session, actor, survey, "survey.restored")
        session.commit()
    return survey
