"""Included in the admin router, which admits only active Gorono administrators."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Response
from sqlalchemy import select

from app.api.deps import Admin, DbSession
from app.api.v1.admin_results import MEDIA_TYPES
from app.core.errors import AppError
from app.models import Survey, SurveyVersion
from app.models.enums import Locale
from app.schemas.results import ExportFormat
from app.schemas.survey import (
    CopyInput,
    Line,
    QuestionCheck,
    QuestionsImported,
    RevisionInput,
    RowState,
    SurveyCreate,
    SurveyListItem,
    SurveyOut,
    SurveySummary,
    SurveyUpdate,
    VersionOut,
)
from app.services import question_import, surveys

router = APIRouter(prefix="/surveys", tags=["surveys"])

ExcelFile = Annotated[bytes, Body(media_type="application/octet-stream")]


@router.get("")
def list_surveys(session: DbSession) -> list[SurveyListItem]:
    query = select(Survey).order_by(Survey.updated_at.desc(), Survey.id)
    answered = surveys.answered(session)
    return [
        SurveyListItem(
            **SurveySummary.model_validate(survey).__dict__,
            title=Line.model_validate(survey.draft["title"]),
            can_unpublish=bool(survey.versions) and survey.id not in answered,
        )
        for survey in session.scalars(query)
    ]


@router.post("", status_code=201)
def create_survey(data: SurveyCreate, session: DbSession, admin: Admin) -> SurveyOut:
    return SurveyOut.model_validate(surveys.create(session, admin, data))


@router.get("/{survey_id}")
def get_survey(survey_id: UUID, session: DbSession) -> SurveyOut:
    survey = session.get(Survey, survey_id)
    if not survey:
        raise AppError(404, "not_found", "Survey not found")
    return SurveyOut.model_validate(survey)


@router.put("/{survey_id}")
def update_survey(
    survey_id: UUID, data: SurveyUpdate, session: DbSession, admin: Admin
) -> SurveyOut:
    return SurveyOut.model_validate(surveys.update(session, admin, survey_id, data))


@router.delete("/{survey_id}", status_code=204)
def delete_survey(survey_id: UUID, session: DbSession, admin: Admin) -> None:
    surveys.delete(session, admin, survey_id)


@router.post("/{survey_id}/copy", status_code=201)
def copy_survey(survey_id: UUID, data: CopyInput, session: DbSession, admin: Admin) -> SurveyOut:
    return SurveyOut.model_validate(surveys.copy(session, admin, survey_id, data.code))


@router.get("/{survey_id}/questions/template", response_class=Response)
def question_template(survey_id: UUID, session: DbSession, locale: Locale = Locale.ru) -> Response:
    return Response(
        question_import.template(session, survey_id, locale),
        media_type=MEDIA_TYPES[ExportFormat.XLSX],
    )


@router.post("/{survey_id}/questions/check")
def check_questions(
    survey_id: UUID, file: ExcelFile, session: DbSession, with_points: bool = True
) -> QuestionCheck:
    return question_import.check(session, survey_id, file, with_points=with_points)


@router.post("/{survey_id}/questions/import", status_code=201)
def import_questions(
    survey_id: UUID,
    file: ExcelFile,
    digest: str,
    revision: int,
    session: DbSession,
    admin: Admin,
    with_points: bool = True,
) -> QuestionsImported:
    survey, rows = question_import.confirm(
        session, admin, survey_id, file, digest, revision, with_points=with_points
    )
    skipped = sum(row.state == RowState.DUPLICATE for row in rows)
    return QuestionsImported(
        survey=SurveyOut.model_validate(survey),
        total=len(rows),
        imported=len(rows) - skipped,
        skipped=skipped,
    )


@router.post("/{survey_id}/publish")
def publish_survey(
    survey_id: UUID, data: RevisionInput, session: DbSession, admin: Admin
) -> SurveyOut:
    return SurveyOut.model_validate(surveys.publish(session, admin, survey_id, data.revision))


@router.post("/{survey_id}/unpublish")
def unpublish_survey(survey_id: UUID, session: DbSession, admin: Admin) -> SurveyOut:
    return SurveyOut.model_validate(surveys.unpublish(session, admin, survey_id))


@router.post("/{survey_id}/archive")
def archive_survey(survey_id: UUID, session: DbSession, admin: Admin) -> SurveyOut:
    return SurveyOut.model_validate(surveys.archive(session, admin, survey_id))


@router.post("/{survey_id}/restore")
def restore_survey(survey_id: UUID, session: DbSession, admin: Admin) -> SurveyOut:
    return SurveyOut.model_validate(surveys.restore(session, admin, survey_id))


@router.get("/{survey_id}/versions/{number}")
def get_version(survey_id: UUID, number: int, session: DbSession) -> VersionOut:
    version = session.scalar(
        select(SurveyVersion).where(
            SurveyVersion.survey_id == survey_id, SurveyVersion.version_number == number
        )
    )
    if not version:
        raise AppError(404, "not_found", "Version not found")
    return VersionOut.model_validate(version)
