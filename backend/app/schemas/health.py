from typing import Literal

from pydantic import BaseModel

CheckStatus = Literal["ok", "unavailable"]


class Liveness(BaseModel):
    status: Literal["ok"] = "ok"


class Checks(BaseModel):
    database: CheckStatus
    redis: CheckStatus


class Readiness(BaseModel):
    status: CheckStatus
    checks: Checks
