import smtplib
from datetime import timedelta
from email.message import EmailMessage

import pytest
from sqlalchemy import select, text, update

from app.core.security import create_access_token, now
from app.models import AuthSession, EmailDelivery, RefreshToken, SchoolMembership, User, UserToken
from app.models.enums import EmailStatus, Role, UserStatus
from app.services import mail
from tests.world import API, PASSWORD, World, link_token

pytestmark = pytest.mark.integration


def test_registration_to_approval(world: World) -> None:
    school = world.school()
    assert world.register(school).status_code == 202
    login = {"email": "new@example.org", "password": PASSWORD}
    browser = world.client()
    denied = browser.post(f"{API}/auth/login", json=login)
    assert (denied.status_code, denied.json()["code"]) == (403, "email_unverified")

    token = link_token(world.deliver())
    verified = browser.post(f"{API}/auth/verify-email", json={"token": token, "password": PASSWORD})
    assert verified.status_code == 200
    assert verified.json()["user"]["status"] == "PENDING_APPROVAL"
    assert verified.json()["user"]["membership"]["role"] == "TEACHER"

    again = browser.post(f"{API}/auth/verify-email", json={"token": token, "password": PASSWORD})
    assert again.json()["code"] == "invalid_token"

    user_id = verified.json()["user"]["id"]
    approved = world.admin().post(f"{API}/admin/users/{user_id}/approve")
    assert approved.json()["status"] == "ACTIVE"
    assert approved.json()["membership"]["status"] == "ACTIVE"
    assert [e.action for e in world.audit()] == [
        "user.registered",
        "user.email_verified",
        "user.approved",
    ]


def test_registration_does_not_reveal_known_emails(world: World) -> None:
    school = world.school()
    world.user("known@example.org", school=school)
    known, unknown = world.register(school, "Known@Example.org"), world.register(school)
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    for path in ("password/forgot", "resend-verification"):
        a, b = (
            world.client().post(f"{API}/auth/{path}", json={"email": email})
            for email in ("known@example.org", "nobody@example.org")
        )
        assert (a.status_code, a.json()) == (b.status_code, b.json())


def test_registering_a_known_email_changes_nothing(world: World) -> None:
    school = world.school()
    world.user("known@example.org", school=school)
    world.register(
        school, "known@example.org", password="attacker password", role="SCHOOL_DIRECTOR"
    )
    assert "#" not in world.deliver().get_content()
    me = world.login("known@example.org").get(f"{API}/auth/me").json()
    assert me["membership"]["role"] == "TEACHER"


def test_link_alone_does_not_verify_someone_elses_registration(world: World) -> None:
    """An attacker registers the victim's address; the victim clicks the link."""
    school = world.school()
    world.register(school, password="attacker password")
    token = link_token(world.deliver())
    response = world.client().post(
        f"{API}/auth/verify-email", json={"token": token, "password": PASSWORD}
    )
    assert response.json()["code"] == "invalid_credentials"
    # The victim's own registration replaces it, and works with either link.
    world.register(school)
    link_token(world.deliver())
    response = world.client().post(
        f"{API}/auth/verify-email", json={"token": token, "password": PASSWORD}
    )
    assert response.status_code == 200


@pytest.mark.parametrize(
    "change",
    [
        {"role": "GORONO_ADMIN"},
        {"status": "ACTIVE"},
        {"password": "short"},
        {"email": "not-an-email"},
        {"first_name": "   "},
    ],
)
def test_registration_rejects_bad_input(world: World, change: dict[str, str]) -> None:
    assert world.register(world.school(), **change).status_code == 422


def test_cannot_register_at_an_archived_school(world: World) -> None:
    archived = world.school(is_active=False)
    assert world.register(archived).json()["code"] == "school_unavailable"
    assert world.client().get(f"{API}/schools").json() == []


def test_expired_verification_link(world: World) -> None:
    world.register(world.school())
    token = link_token(world.deliver())
    world.session.execute(update(UserToken).values(expires_at=now()))
    world.session.commit()
    response = world.client().post(
        f"{API}/auth/verify-email", json={"token": token, "password": PASSWORD}
    )
    assert response.json()["code"] == "invalid_token"


def test_password_reset_ends_every_login(world: World) -> None:
    world.user("a@example.org", school=world.school())
    old = world.login("a@example.org")
    world.client().post(f"{API}/auth/password/forgot", json={"email": "a@example.org"})
    data = {"token": link_token(world.deliver()), "password": "a brand new password"}
    assert world.client().post(f"{API}/auth/password/reset", json=data).status_code == 204
    assert world.client().post(f"{API}/auth/password/reset", json=data).status_code == 400
    assert old.get(f"{API}/auth/me").status_code == 401
    assert old.post(f"{API}/auth/refresh").status_code == 401
    world.login("a@example.org", "a brand new password")


def test_verification_token_cannot_reset_a_password(world: World) -> None:
    world.register(world.school())
    data = {"token": link_token(world.deliver()), "password": "a brand new password"}
    assert world.client().post(f"{API}/auth/password/reset", json=data).status_code == 400


def test_refresh_rotates_and_detects_reuse(world: World) -> None:
    world.user("a@example.org", school=world.school())
    client = world.login("a@example.org")
    stolen = client.cookies["gorono_refresh"]
    assert client.post(f"{API}/auth/refresh").status_code == 200
    assert client.cookies["gorono_refresh"] != stolen

    # A second tab using the old token at the same moment is fine.
    path = {"path": "/api/v1/auth"}
    tab = world.client()
    tab.cookies.set("gorono_refresh", stolen, **path)
    assert tab.post(f"{API}/auth/refresh").status_code == 200

    # Later it is treated as theft, and the whole login ends.
    world.session.execute(
        update(RefreshToken)
        .where(RefreshToken.used_at.is_not(None))
        .values(used_at=now() - timedelta(minutes=1))
    )
    world.session.commit()
    thief = world.client()
    thief.cookies.set("gorono_refresh", stolen, **path)
    assert thief.post(f"{API}/auth/refresh").status_code == 401
    assert client.post(f"{API}/auth/refresh").status_code == 401
    assert client.get(f"{API}/auth/me").status_code == 401
    assert world.audit()[-1].action == "auth.refresh_reuse"


def test_logout_is_immediate(world: World) -> None:
    world.user("a@example.org", school=world.school())
    client = world.login("a@example.org")
    assert client.post(f"{API}/auth/logout").status_code == 204
    assert client.get(f"{API}/auth/me").status_code == 401
    assert client.post(f"{API}/auth/refresh").status_code == 401


def test_cookie_endpoints_reject_other_origins(world: World) -> None:
    world.user("a@example.org", school=world.school())
    client = world.login("a@example.org")
    evil = {"Origin": "https://evil.example"}
    assert client.post(f"{API}/auth/refresh", headers=evil).status_code == 403
    assert client.post(f"{API}/auth/logout", headers=evil).status_code == 403


def test_a_second_address_can_be_allowed_in_development(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings

    lan = {"Origin": "http://192.168.0.2:3000"}
    assert world.client().post(f"{API}/auth/refresh", headers=lan).status_code == 403
    monkeypatch.setenv("LAN_ORIGIN", lan["Origin"])
    get_settings.cache_clear()
    assert world.client().post(f"{API}/auth/refresh", headers=lan).status_code == 401


def test_refresh_cookie_attributes(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_BASE_URL", "https://gorono.example")
    from app.core.config import get_settings

    get_settings.cache_clear()
    world.user("a@example.org", school=world.school())
    response = world.client().post(
        f"{API}/auth/login", json={"email": "a@example.org", "password": PASSWORD}
    )
    cookie = response.headers["set-cookie"].lower()
    for attribute in ("httponly", "secure", "samesite=strict", "path=/api/v1/auth"):
        assert attribute in cookie


def test_forged_and_expired_access_tokens(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    user = world.user("a@example.org", school=world.school())
    world.login("a@example.org")
    session_id = world.session.scalars(
        select(AuthSession.id).where(AuthSession.user_id == user.id)
    ).one()
    client = world.client()
    good = create_access_token(session_id)
    monkeypatch.setattr("app.core.security.now", lambda: now() - timedelta(hours=1))
    expired = create_access_token(session_id)
    head, body, _ = good.split(".")
    for token, status in ((good, 200), (expired, 401), (f"{head}.{body}.x", 401), ("x", 401)):
        response = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == status


def test_login_is_rate_limited_per_account(world: World) -> None:
    client = world.client()
    data = {"email": "a@example.org", "password": "wrong"}
    codes = [client.post(f"{API}/auth/login", json=data).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]
    other = client.post(f"{API}/auth/login", json=data | {"email": "b@example.org"})
    assert other.status_code == 401


def test_login_is_rate_limited_per_address(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.api.v1.auth.LOGINS", 3)
    client = world.client()
    codes = [
        client.post(
            f"{API}/auth/login", json={"email": f"p{number}@example.org", "password": "wrong"}
        ).status_code
        for number in range(4)
    ]
    assert codes == [401] * 3 + [429]


def test_login_refuses_to_run_without_rate_limits(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings
    from app.core.rate_limit import get_redis

    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:1/0")
    get_settings.cache_clear()
    get_redis.cache_clear()
    data = {"email": "a@example.org", "password": PASSWORD}
    assert world.client().post(f"{API}/auth/login", json=data).status_code == 503


def test_secrets_are_stored_hashed(world: World) -> None:
    world.register(world.school())
    raw = link_token(world.deliver())
    user = world.session.scalars(select(User)).one()
    assert user.password_hash.startswith("$argon2id$")
    tables = ("users", "user_tokens", "email_deliveries", "audit_events")
    for table in tables:
        rows = world.session.execute(text(f"SELECT * FROM {table}")).all()  # noqa: S608
        assert raw not in str(rows)
        assert PASSWORD not in str(rows)
    assert "new@example.org" not in str([e.details for e in world.audit()])


def test_email_failure_is_recorded_and_retried(world: World) -> None:
    world.register(world.school())
    delivery_id = world.queued[0]

    def broken(message: EmailMessage) -> None:
        raise smtplib.SMTPServerDisconnected

    with pytest.raises(mail.MailError):
        mail.deliver(world.session, delivery_id, broken)
    delivery = world.session.get_one(EmailDelivery, delivery_id)
    assert (delivery.status, delivery.attempts) == (EmailStatus.FAILED, 1)
    assert world.session.scalars(select(UserToken)).all() == []

    world.deliver()
    mail.deliver(world.session, delivery_id, world.inbox.append)  # redelivered by the queue
    assert (delivery.status, delivery.attempts, len(world.inbox)) == (EmailStatus.SENT, 2, 1)


def test_emails_follow_the_chosen_language(world: World) -> None:
    world.register(world.school(), locale="ky")
    message = world.deliver()
    assert "ырастаңыз" in message["Subject"]
    assert "/ky/verify-email#" in message.get_content()


def test_database_allows_one_current_membership(world: World) -> None:
    from sqlalchemy.exc import IntegrityError

    school = world.school()
    user = world.user("a@example.org", school=school)
    world.session.add(
        SchoolMembership(user_id=user.id, school_id=school.id, role=Role.TEACHER, status="ACTIVE")
    )
    with pytest.raises(IntegrityError):
        world.session.commit()
    world.session.rollback()
    assert world.status("a@example.org") == UserStatus.ACTIVE


def test_changing_a_password_ends_other_logins(world: World) -> None:
    world.user("a@example.org", school=world.school())
    client, elsewhere = world.login("a@example.org"), world.login("a@example.org")
    path = f"{API}/auth/password/change"
    wrong = {"current_password": "not the password", "password": "a brand new password"}
    answer = client.post(path, json=wrong)
    assert (answer.status_code, answer.json()["code"]) == (400, "current_password_wrong")
    assert elsewhere.get(f"{API}/auth/me").status_code == 200

    answer = client.post(path, json=wrong | {"current_password": PASSWORD})
    assert answer.status_code == 200
    assert elsewhere.get(f"{API}/auth/me").status_code == 401
    client.headers["Authorization"] = f"Bearer {answer.json()['access_token']}"
    assert client.get(f"{API}/auth/me").status_code == 200
    assert client.post(f"{API}/auth/refresh").status_code == 200
    world.login("a@example.org", "a brand new password")
    assert [event.action for event in world.audit()] == ["user.password_changed"]


def test_guessing_the_current_password_is_limited(world: World) -> None:
    world.user("a@example.org", school=world.school())
    client = world.login("a@example.org")
    data = {"current_password": "guess", "password": "a brand new password"}
    path = f"{API}/auth/password/change"
    codes = [client.post(path, json=data).status_code for _ in range(11)]
    assert codes == [400] * 10 + [429]


def test_a_person_chooses_their_language(world: World) -> None:
    world.user("a@example.org", school=world.school())
    client = world.login("a@example.org")
    answer = client.put(f"{API}/auth/me/language", json={"locale": "ky"})
    assert answer.json()["preferred_locale"] == "ky"
    assert client.get(f"{API}/auth/me").json()["preferred_locale"] == "ky"
