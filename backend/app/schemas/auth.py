from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.models.enums import Locale
from app.schemas.common import Email, Input, Name, NewPassword, OptionalName, Password, Token
from app.schemas.organization import RespondentRole, UserOut, check_school

SecondStepCode = Annotated[str, Field(min_length=1, max_length=32)]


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
    code: SecondStepCode | None = None


class VerifyEmailInput(Input):
    token: Token
    password: Password


class EmailInput(Input):
    email: Email


class ResetPasswordInput(Input):
    token: Token
    password: NewPassword


class ChangePasswordInput(Input):
    current_password: Password
    password: NewPassword


class LanguageInput(Input):
    locale: Locale


class SignedInUserOut(UserOut):
    # Set by the service: they depend on a setting of the whole site.
    asks_second_step: bool = False
    needs_second_step: bool = False
    second_step_locked: bool = False


class SessionOut(BaseModel):
    access_token: str
    expires_in: int
    user: SignedInUserOut


class SecondStepSetupInput(Input):
    code: SecondStepCode | None = None


class SecondStepConfirmInput(Input):
    code: SecondStepCode


class SiteSettingsOut(BaseModel):
    second_step_required: bool


class SecondStepRequiredInput(Input):
    required: bool
    code: SecondStepCode | None = None


class SecondStepSetup(BaseModel):
    secret: str
    image: str  # a QR code as a data: address


class SecondStepDone(SessionOut):
    recovery_codes: list[str]
