from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import DbSession
from app.models import School
from app.schemas.organization import PublicSchool

router = APIRouter(prefix="/schools", tags=["schools"])


@router.get("")
def list_active_schools(session: DbSession) -> list[PublicSchool]:
    """Public: the registration form needs it before anyone can sign in."""
    query = select(School).where(School.is_active).order_by(School.name_ru)
    return [PublicSchool.model_validate(school) for school in session.scalars(query)]
