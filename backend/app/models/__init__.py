"""Import every model here so Alembic sees it in Base.metadata."""

from app.models.assignment import (
    AnonymousResponse,
    AssignmentRecipient,
    AssignmentTarget,
    PublicResponse,
    SurveyAssignment,
    SurveyResponse,
)
from app.models.auth import AuthSession, RecoveryCode, RefreshToken, UserToken
from app.models.base import Base
from app.models.governance import AuditEvent, EmailDelivery, SiteSettings, SiteText
from app.models.notification import Notification
from app.models.organization import Place, School, SchoolLocation, SchoolMembership, User
from app.models.survey import Survey, SurveyCategory, SurveyVersion

__all__ = [
    "AnonymousResponse",
    "AssignmentRecipient",
    "AssignmentTarget",
    "AuditEvent",
    "AuthSession",
    "Base",
    "EmailDelivery",
    "Notification",
    "Place",
    "PublicResponse",
    "RecoveryCode",
    "RefreshToken",
    "School",
    "SchoolLocation",
    "SchoolMembership",
    "SiteSettings",
    "SiteText",
    "Survey",
    "SurveyAssignment",
    "SurveyCategory",
    "SurveyResponse",
    "SurveyVersion",
    "User",
    "UserToken",
]
