"""The only survey endpoints that need no login. The code in the link opens one survey."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path

from app.api.deps import DbSession
from app.api.v1.auth import ClientIp
from app.core.rate_limit import Limit, enforce
from app.schemas.public import PublicAnswersInput, PublicSurvey
from app.services import public_links

router = APIRouter(prefix="/public/surveys", tags=["public"])

LinkCode = Annotated[str, Path(max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]


@router.get("/{code}")
def get_survey(code: LinkCode, visit: UUID, session: DbSession, ip: ClientIp) -> PublicSurvey:
    # Generous: a whole school often shares one address.
    enforce(Limit("public-open-ip", ip, 600))
    return public_links.view(session, code, visit)


@router.post("/{code}/submit", status_code=204)
def submit(code: LinkCode, data: PublicAnswersInput, session: DbSession, ip: ClientIp) -> None:
    enforce(Limit("public-submit-ip", ip, 150))
    public_links.submit(session, code, data)
