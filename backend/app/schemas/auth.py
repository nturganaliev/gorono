from uuid import UUID

from pydantic import BaseModel, model_validator

from app.models.enums import Locale
from app.schemas.common import Email, Input, Name, NewPassword, OptionalName, Password, Token
from app.schemas.organization import RespondentRole, UserOut, check_school


class RegisterInput(Input):
    email: Email
    password: NewPassword
    last_name: Name
    first_name: Name
    middle_name: OptionalName = ""
    school_id: UUID | None = None
    role: RespondentRole
    locale: Locale

    @model_validator(mode="after")
    def school_matches_role(self) -> "RegisterInput":
        check_school(self.role, self.school_id)
        return self


class LoginInput(Input):
    email: Email
    password: Password


class VerifyEmailInput(Input):
    token: Token
    password: Password


class EmailInput(Input):
    email: Email


class ResetPasswordInput(Input):
    token: Token
    password: NewPassword


class SessionOut(BaseModel):
    access_token: str
    expires_in: int
    user: UserOut
