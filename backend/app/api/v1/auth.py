from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import ActiveUser, ApprovedUser, DbSession, SignedInUser
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import Limit, enforce
from app.schemas.auth import (
    ChangePasswordInput,
    EmailInput,
    LanguageInput,
    LoginInput,
    RegisterInput,
    ResetPasswordInput,
    SecondStepConfirmInput,
    SecondStepDone,
    SecondStepSetup,
    SecondStepSetupInput,
    SessionOut,
    SignedInUserOut,
    VerifyEmailInput,
)
from app.schemas.common import Accepted
from app.schemas.organization import OwnDetailsInput
from app.services import accounts, second_step, sessions
from app.services.sessions import IssuedSession

router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE = "gorono_refresh"
COOKIE_PATH = "/api/v1/auth"
RefreshCookie = Annotated[str | None, Cookie(alias=COOKIE)]


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


ClientIp = Annotated[str, Depends(client_ip)]


def same_origin(request: Request) -> None:
    """CSRF guard for endpoints that act on the cookie, on top of SameSite=Strict."""
    origin = request.headers.get("origin")
    settings = get_settings()
    if origin and origin not in (settings.app_base_url, settings.lan_origin):
        raise AppError(403, "forbidden", "Wrong origin")


# In 15 minutes from one address, which many schools can share. Guessing a password is stopped
# by the limits per account.
LOGINS = 3_000


def limit_ip(scope: str, ip: str, maximum: int = 300) -> Limit:
    # Generous: a whole school often shares one address.
    return Limit(f"{scope}-ip", ip, maximum)


def respond(session: Session, response: Response, issued: IssuedSession) -> SessionOut:
    settings = get_settings()
    response.set_cookie(
        COOKIE,
        issued.refresh_token,
        max_age=settings.refresh_token_days * 86400,
        path=COOKIE_PATH,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="strict",
    )
    response.headers["Cache-Control"] = "no-store"
    return SessionOut(
        access_token=issued.access_token,
        expires_in=settings.access_token_minutes * 60,
        user=second_step.describe(session, issued.user),
    )


@router.post("/register", status_code=202)
def register(data: RegisterInput, session: DbSession, ip: ClientIp) -> Accepted:
    enforce(limit_ip("register", ip), Limit("register-email", data.email, 5))
    accounts.register(session, data)
    return Accepted()


@router.post("/verify-email")
def verify_email(
    data: VerifyEmailInput, session: DbSession, ip: ClientIp, response: Response
) -> SessionOut:
    enforce(limit_ip("verify", ip), Limit("verify-token", data.token, 10))
    return respond(session, response, accounts.verify_email(session, data.token, data.password))


@router.post("/resend-verification", status_code=202)
def resend_verification(data: EmailInput, session: DbSession, ip: ClientIp) -> Accepted:
    enforce(limit_ip("resend", ip), Limit("resend-email", data.email, 5))
    accounts.resend_verification(session, data.email)
    return Accepted()


@router.post("/login")
def login(data: LoginInput, session: DbSession, ip: ClientIp, response: Response) -> SessionOut:
    enforce(
        limit_ip("login", ip, LOGINS),
        Limit("login-email-ip", f"{data.email}|{ip}", 10),
        Limit("login-email", data.email, 50),
    )
    return respond(session, response, accounts.login(session, data.email, data.password, data.code))


@router.post("/refresh", dependencies=[Depends(same_origin)])
def refresh(session: DbSession, response: Response, token: RefreshCookie = None) -> SessionOut:
    return respond(session, response, sessions.refresh(session, token))


@router.post("/logout", status_code=204, dependencies=[Depends(same_origin)])
def logout(session: DbSession, response: Response, token: RefreshCookie = None) -> None:
    sessions.end(session, token)
    response.delete_cookie(COOKIE, path=COOKIE_PATH)


@router.post("/password/forgot", status_code=202)
def forgot_password(data: EmailInput, session: DbSession, ip: ClientIp) -> Accepted:
    enforce(limit_ip("forgot", ip), Limit("forgot-email", data.email, 5))
    accounts.forgot_password(session, data.email)
    return Accepted()


@router.post("/password/reset", status_code=204)
def reset_password(data: ResetPasswordInput, session: DbSession, ip: ClientIp) -> None:
    enforce(limit_ip("reset", ip))
    accounts.reset_password(session, data.token, data.password)


@router.post("/password/change")
def change_password(
    data: ChangePasswordInput, user: SignedInUser, session: DbSession, response: Response
) -> SessionOut:
    enforce(Limit("change-password", str(user.id), 10))
    issued = accounts.change_password(session, user.id, data.current_password, data.password)
    return respond(session, response, issued)


@router.post("/second-step/setup")
def set_up_second_step(
    data: SecondStepSetupInput, user: ApprovedUser, session: DbSession, response: Response
) -> SecondStepSetup:
    response.headers["Cache-Control"] = "no-store"
    return second_step.set_up(session, user, data.code)


@router.post("/second-step/confirm")
def confirm_second_step(
    data: SecondStepConfirmInput, user: ApprovedUser, session: DbSession, response: Response
) -> SecondStepDone:
    issued, codes = second_step.confirm(session, user, data.code)
    return SecondStepDone(**dict(respond(session, response, issued)), recovery_codes=codes)


@router.post("/second-step/off")
def turn_off_second_step(
    data: SecondStepSetupInput, user: ActiveUser, session: DbSession
) -> SignedInUserOut:
    return second_step.describe(session, second_step.turn_off(session, user, data.code))


@router.get("/me")
def me(user: SignedInUser, session: DbSession) -> SignedInUserOut:
    return second_step.describe(session, user)


@router.put("/me/language")
def set_language(data: LanguageInput, user: SignedInUser, session: DbSession) -> SignedInUserOut:
    return second_step.describe(session, accounts.set_language(session, user, data.locale))


@router.put("/me/details")
def correct_own_details(
    data: OwnDetailsInput, user: ActiveUser, session: DbSession
) -> SignedInUserOut:
    if data.current_password:  # as many guesses as when changing the password
        enforce(Limit("change-password", str(user.id), 10))
    return second_step.describe(session, accounts.correct_own_details(session, user.id, data))
