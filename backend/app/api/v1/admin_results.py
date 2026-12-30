"""Included in the admin router, which admits only active Gorono administrators."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import AwareDatetime

from app.api.deps import Admin, DbSession
from app.core.pagination import PageParams
from app.models.enums import Locale, Role
from app.schemas.common import Page
from app.schemas.results import (
    AnswerRow,
    ExportFormat,
    ExportKind,
    PersonAnswers,
    Results,
    ResultsSummary,
)
from app.services import export, results
from app.services.results import Audience

router = APIRouter(prefix="/results", tags=["results"])

MEDIA_TYPES = {
    ExportFormat.CSV: "text/csv; charset=utf-8",
    ExportFormat.XLSX: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def audience(
    school_id: UUID | None = None, role: Role | None = None, place_id: UUID | None = None
) -> Audience:
    return Audience(school_id, role, place_id)


Filter = Annotated[Audience, Depends(audience)]


@router.get("")
def list_results(
    session: DbSession,
    admin: Admin,
    audience: Filter,
    opened_from: AwareDatetime | None = None,
    opened_to: AwareDatetime | None = None,
) -> list[ResultsSummary]:
    return results.overview(session, admin, audience, opened_from, opened_to)


@router.get("/{assignment_id}")
def get_results(
    assignment_id: UUID,
    session: DbSession,
    admin: Admin,
    audience: Filter,
    compare_with: UUID | None = None,
) -> Results:
    return results.view(session, admin, assignment_id, audience, compare_with)


@router.get("/{assignment_id}/answers")
def list_answers(
    assignment_id: UUID,
    session: DbSession,
    admin: Admin,
    audience: Filter,
    pages: Annotated[PageParams, Depends()],
) -> Page[AnswerRow]:
    return results.list_answers(session, admin, assignment_id, audience, pages)


@router.get("/{assignment_id}/answers/{response_id}")
def get_answer(
    assignment_id: UUID, response_id: UUID, session: DbSession, admin: Admin
) -> PersonAnswers:
    return results.one_answer(session, admin, assignment_id, response_id)


@router.get("/{assignment_id}/export", response_class=Response)
def export_results(
    assignment_id: UUID,
    session: DbSession,
    admin: Admin,
    audience: Filter,
    kind: ExportKind,
    format: ExportFormat,
    locale: Locale = Locale.ru,
) -> Response:
    data = export.export(session, admin, assignment_id, audience, kind, format, locale)
    return Response(
        data,
        media_type=MEDIA_TYPES[format],
        headers={
            "Content-Disposition": f'attachment; filename="results-{kind}.{format}"',
            "Cache-Control": "no-store",
        },
    )
