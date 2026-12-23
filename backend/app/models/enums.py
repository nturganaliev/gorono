from enum import StrEnum


class Role(StrEnum):
    GORONO_ADMIN = "GORONO_ADMIN"
    SCHOOL_DIRECTOR = "SCHOOL_DIRECTOR"
    SCHOOL_DEPUTY = "SCHOOL_DEPUTY"
    TEACHER = "TEACHER"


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


class EmailTemplate(StrEnum):
    VERIFY_EMAIL = "VERIFY_EMAIL"
    ACCOUNT_EXISTS = "ACCOUNT_EXISTS"
    RESET_PASSWORD = "RESET_PASSWORD"  # noqa: S105


class EmailStatus(StrEnum):
    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"


class Locale(StrEnum):
    ru = "ru"
    ky = "ky"
