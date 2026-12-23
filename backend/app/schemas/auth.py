from uuid import UUID

from pydantic import BaseModel

from app.models.enums import Locale
from app.schemas.common import Email, Input, Name, NewPassword, OptionalName, Password, Token
from app.schemas.organization import SchoolRole, UserOut


class RegisterInput(Input):
    email: Email
    password: NewPassword
    last_name: Name
    first_name: Name
    middle_name: OptionalName = ""
    school_id: UUID
    role: SchoolRole
    locale: Locale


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
