"""Import every model here so Alembic sees it in Base.metadata."""

from app.models.auth import AuthSession, RefreshToken, UserToken
from app.models.base import Base
from app.models.governance import AuditEvent, EmailDelivery
from app.models.organization import School, SchoolMembership, User

__all__ = [
    "AuditEvent",
    "AuthSession",
    "Base",
    "EmailDelivery",
    "RefreshToken",
    "School",
    "SchoolMembership",
    "User",
    "UserToken",
]
