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

# In 15 minutes from one address. High: a whole school often shares one address, and behind
# some networks the server sees every visitor under the same one (ADR 0020).
OPENS = 12_000
ANSWERS = 3_000

LinkCode = Annotated[str, Path(max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]


@router.get("/{code}")
def get_survey(code: LinkCode, visit: UUID, session: DbSession, ip: ClientIp) -> PublicSurvey:
    enforce(Limit("public-open-ip", ip, OPENS))
    return public_links.view(session, code, visit)


@router.post("/{code}/submit", status_code=204)
def submit(code: LinkCode, data: PublicAnswersInput, session: DbSession, ip: ClientIp) -> None:
    enforce(Limit("public-submit-ip", ip, ANSWERS))
    public_links.submit(session, code, data)
