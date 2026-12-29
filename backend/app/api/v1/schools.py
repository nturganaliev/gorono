from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import DbSession
from app.models import Place, School
from app.models.enums import Locale
from app.schemas.organization import PlaceOut, SchoolChoice, SchoolPoint
from app.services import administration, texts

router = APIRouter(tags=["schools"])


@router.get("/places")
def list_places(session: DbSession) -> list[PlaceOut]:
    """Public for the same reason as the schools."""
    return [PlaceOut.model_validate(place) for place in session.scalars(select(Place))]


@router.get("/schools")
def list_active_schools(session: DbSession) -> list[SchoolChoice]:
    """Public: the registration form needs it before anyone can sign in."""
    query = select(School).where(School.is_active).order_by(School.name_ru)
    return [SchoolChoice.model_validate(school) for school in session.scalars(query)]


@router.get("/schools/locations")
def list_school_locations(session: DbSession) -> list[SchoolPoint]:
    """Public, like the list of schools. Schools without a known place are left out."""
    return administration.school_points(session)


@router.get("/texts")
def changed_texts(session: DbSession, locale: Locale) -> dict[str, str]:
    """Public: every page shows them, the login page included."""
    return texts.changed(session, locale)
