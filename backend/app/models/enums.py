from enum import StrEnum


class Role(StrEnum):
    GORONO_ADMIN = "GORONO_ADMIN"
    SCHOOL_DIRECTOR = "SCHOOL_DIRECTOR"
    SCHOOL_DEPUTY = "SCHOOL_DEPUTY"
    TEACHER = "TEACHER"
    SCHOOL_ORGANIZER = "SCHOOL_ORGANIZER"
    DEVELOPMENT_SPECIALIST = "DEVELOPMENT_SPECIALIST"


# Gorono's own staff: they belong to no school.
SCHOOLLESS_ROLES = {Role.GORONO_ADMIN, Role.DEVELOPMENT_SPECIALIST}
# Directors see all staff of their school, deputies its teachers.
SCHOOL_LEADERS = {Role.SCHOOL_DIRECTOR, Role.SCHOOL_DEPUTY}


class UserStatus(StrEnum):
    EMAIL_UNVERIFIED = "EMAIL_UNVERIFIED"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    ACTIVE = "ACTIVE"
    REJECTED = "REJECTED"
    SUSPENDED = "SUSPENDED"


class MembershipStatus(StrEnum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    REJECTED = "REJECTED"
    ENDED = "ENDED"


class TokenPurpose(StrEnum):
    VERIFY_EMAIL = "VERIFY_EMAIL"
    RESET_PASSWORD = "RESET_PASSWORD"  # noqa: S105
    INVITATION = "INVITATION"


class EmailTemplate(StrEnum):
    VERIFY_EMAIL = "VERIFY_EMAIL"
    ACCOUNT_EXISTS = "ACCOUNT_EXISTS"
    RESET_PASSWORD = "RESET_PASSWORD"  # noqa: S105
    INVITATION = "INVITATION"
    RESET_BY_ADMIN = "RESET_BY_ADMIN"
    EMAIL_CHANGED = "EMAIL_CHANGED"
    SURVEY_ASSIGNED = "SURVEY_ASSIGNED"
    SURVEY_REMINDER = "SURVEY_REMINDER"


class NotificationType(StrEnum):
    SURVEY_ASSIGNED = "SURVEY_ASSIGNED"
    SURVEY_REMINDER = "SURVEY_REMINDER"


class EmailStatus(StrEnum):
    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"
    REFUSED = "REFUSED"  # no such address: trying again is pointless


class AssessmentType(StrEnum):
    """A survey asks for opinions; a test has correct answers (ADR 0015)."""

    SURVEY = "SURVEY"
    TEST = "TEST"


class SurveyKind(StrEnum):
    PERMANENT = "PERMANENT"
    PERIODIC = "PERIODIC"


class AnonymityMode(StrEnum):
    IDENTIFIED = "IDENTIFIED"
    ANONYMOUS = "ANONYMOUS"


class SurveyStatus(StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


class AssignmentChannel(StrEnum):
    ACCOUNTS = "ACCOUNTS"  # chosen people, who sign in
    PUBLIC = "PUBLIC"  # whoever has the link (ADR 0020)


class AssignmentStatus(StrEnum):
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    CLOSED = "CLOSED"


class Progress(StrEnum):
    """Derived from the recipient's attempts and draft; not stored."""

    ASSIGNED = "ASSIGNED"
    STARTED = "STARTED"
    SUBMITTED = "SUBMITTED"


class Locale(StrEnum):
    ru = "ru"
    ky = "ky"
