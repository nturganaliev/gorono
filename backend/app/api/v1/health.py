from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.schemas.health import Liveness, Readiness
from app.services.health import HealthService

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def live() -> Liveness:
    """The process is up. Does not touch dependencies."""
    return Liveness()


@router.get("/ready", responses={503: {"model": Readiness}})
def ready(response: Response, service: Annotated[HealthService, Depends()]) -> Readiness:
    """The process can serve traffic: PostgreSQL and Redis both answer."""
    result = service.readiness()
    if result.status != "ok":
        response.status_code = 503
    return result
