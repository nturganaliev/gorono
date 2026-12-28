"""Survey drafts and their immutable published versions."""

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Survey, SurveyVersion, User
from app.models.enums import SurveyStatus
from app.schemas.survey import SurveyContent, SurveyInput, SurveyUpdate, problems
from app.services import audit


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


def _editable(session: Session, survey_id: UUID, revision: int) -> Survey:
    survey = _locked(session, survey_id)
    if survey.status == SurveyStatus.ARCHIVED:
        raise AppError(409, "survey_archived", "Restore the survey first")
    if survey.revision != revision:
        raise AppError(409, "edit_conflict", "Someone else changed this survey")
    return survey


def create(session: Session, actor: User, data: SurveyInput) -> Survey:
    survey = Survey(
        code=data.code,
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
    survey = _editable(session, survey_id, data.revision)
    survey.code = data.code
    survey.kind = data.kind
    survey.anonymity_mode = data.anonymity_mode
    survey.draft = data.content.model_dump(mode="json")
    survey.revision += 1
    _flush(session)
    _record(session, actor, survey, "survey.updated", revision=survey.revision)
    session.commit()
    return survey


def publish(session: Session, actor: User, survey_id: UUID, revision: int) -> Survey:
    survey = _editable(session, survey_id, revision)
    if survey.published_revision == survey.revision:
        raise AppError(409, "nothing_to_publish", "The latest changes are already published")
    found = problems(SurveyContent.model_validate(survey.draft))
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
            published_by=actor.id,
        )
    )
    survey.status = SurveyStatus.PUBLISHED
    survey.published_revision = survey.revision
    _record(session, actor, survey, "survey.published", version=number)
    session.commit()
    return survey


def delete(session: Session, actor: User, survey_id: UUID) -> None:
    """Only before the first publication: later there are versions, assignments and answers."""
    survey = _locked(session, survey_id)
    if survey.versions:
        raise AppError(409, "survey_published", "A published survey can only be archived")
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
