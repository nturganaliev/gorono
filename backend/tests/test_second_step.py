import base64
import sys

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app import cli
from app.core import totp
from app.core.errors import AppError
from app.core.security import now
from app.models.enums import Role, UserStatus
from app.services import second_step
from tests.world import API, PASSWORD, World, link_token

EMAIL = "admin@example.org"


@pytest.mark.parametrize(
    ("moment", "code"), [(59, "287082"), (1111111109, "081804"), (20000000000, "353130")]
)
def test_codes_match_the_standard(moment: int, code: str) -> None:
    """The examples of RFC 6238, appendix B."""
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert totp.code_at(secret, moment // 30) == code
    assert totp.matching_step(secret, code, moment + 30) == moment // 30
    assert totp.matching_step(secret, code, moment + 90) is None
    assert totp.matching_step(secret, "\u0661", moment) is None


def current(secret: str, offset: int = 0) -> str:
    return totp.code_at(secret, int(now().timestamp()) // 30 + offset)


def sign_in(world: World, code: str | None = None, password: str = PASSWORD) -> Response:
    data = {"email": EMAIL, "password": password, "code": code}
    return world.client().post(f"{API}/auth/login", json=data)


def outcome(response: Response) -> tuple[int, str]:
    return response.status_code, response.json().get("code", "")


def set_up(client: TestClient, code: str | None = None) -> str:
    response = client.post(f"{API}/auth/second-step/setup", json={"code": code})
    assert response.status_code == 200, response.text
    assert response.json()["image"].startswith("data:image/svg+xml")
    return str(response.json()["secret"])


@pytest.mark.integration
def test_an_administrator_must_set_up_the_second_step(world: World) -> None:
    world.user(EMAIL, Role.GORONO_ADMIN, second_step=False)
    client, other = world.login(EMAIL), world.login(EMAIL)
    assert client.get(f"{API}/auth/me").json()["mfa_enabled"] is False
    assert outcome(client.get(f"{API}/admin/users")) == (403, "second_step_setup_required")

    path = f"{API}/auth/second-step/confirm"
    assert outcome(client.post(path, json={"code": "000000"})) == (422, "second_step_invalid")
    secret = set_up(client)
    assert sign_in(world).status_code == 200  # not in force yet
    code = current(secret)
    done = client.post(path, json={"code": code})
    assert done.status_code == 200, done.text
    assert "gorono_refresh" in done.headers["set-cookie"]
    assert done.json()["user"]["mfa_enabled"] is True
    codes = done.json()["recovery_codes"]
    assert len(set(codes)) == 8

    for old in (client, other):  # logged in with the password alone
        assert old.get(f"{API}/auth/me").status_code == 401
    client.headers["Authorization"] = f"Bearer {done.json()['access_token']}"
    assert client.get(f"{API}/admin/users").status_code == 200
    assert secret not in client.get(f"{API}/admin/users").text

    assert outcome(sign_in(world)) == (401, "second_step_required")
    assert outcome(sign_in(world, code)) == (401, "second_step_invalid")  # spent
    assert sign_in(world, current(secret, 1)).status_code == 200
    assert sign_in(world, codes[0].lower().replace("-", " ").replace("o", "0")).status_code == 200
    assert outcome(sign_in(world, codes[0])) == (401, "second_step_invalid")

    actions = [event.action for event in world.audit()]
    assert actions == ["user.second_step_enabled", "auth.recovery_code_used"]


@pytest.mark.integration
def test_the_password_comes_first(world: World) -> None:
    world.user(EMAIL, Role.GORONO_ADMIN)
    assert outcome(sign_in(world, password="wrong")) == (401, "invalid_credentials")


@pytest.mark.integration
def test_codes_cannot_be_guessed(world: World) -> None:
    user = world.user(EMAIL, Role.GORONO_ADMIN)
    for _ in range(10):  # the limit on passwords would hide this one
        with pytest.raises(AppError, match="Wrong or used code"):
            second_step.check(world.session, user, "000000")
    with pytest.raises(AppError, match="Too many"):
        second_step.check(world.session, user, world.code(EMAIL))


@pytest.mark.integration
def test_replacing_the_phone_needs_a_current_code(world: World) -> None:
    client = world.admin(EMAIL)
    path = f"{API}/auth/second-step/setup"
    assert outcome(client.post(path, json={})) == (401, "second_step_required")
    assert outcome(client.post(path, json={"code": "000000"})) == (401, "second_step_invalid")
    secret = set_up(client, world.code(EMAIL))
    # The old phone works until the new one is confirmed.
    world.login(EMAIL)
    done = client.post(f"{API}/auth/second-step/confirm", json={"code": current(secret)})
    assert done.status_code == 200
    assert outcome(sign_in(world, current(secret, 1))) == (200, "")


@pytest.mark.integration
def test_only_administrators_can_set_it_up(world: World) -> None:
    world.user("t@example.org", school=world.school())
    world.user(EMAIL, Role.GORONO_ADMIN, status=UserStatus.PENDING_APPROVAL, second_step=False)
    for client, expected in (
        (world.client(), 401),
        (world.login("t@example.org"), 403),
        (world.login(EMAIL), 403),
    ):
        for action in ("setup", "confirm"):
            response = client.post(f"{API}/auth/second-step/{action}", json={"code": "123456"})
            assert response.status_code == expected


@pytest.mark.integration
def test_a_password_reset_does_not_skip_the_second_step(world: World) -> None:
    world.user(EMAIL, Role.GORONO_ADMIN)
    world.client().post(f"{API}/auth/password/forgot", json={"email": EMAIL})
    data = {"token": link_token(world.deliver()), "password": "a brand new password"}
    assert world.client().post(f"{API}/auth/password/reset", json=data).status_code == 204
    answer = sign_in(world, password="a brand new password")
    assert outcome(answer) == (401, "second_step_required")


@pytest.mark.integration
def test_the_server_can_reset_a_lost_phone(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    client = world.admin(EMAIL)
    monkeypatch.setattr(sys, "argv", ["cli", "reset-second-step", "--email", EMAIL.upper()])
    cli.main()
    assert "set it up again" in capsys.readouterr().out
    assert client.get(f"{API}/auth/me").status_code == 401
    assert outcome(world.login(EMAIL).get(f"{API}/admin/users"))[1] == "second_step_setup_required"
    assert world.audit()[-1].action == "user.second_step_reset"
    with pytest.raises(SystemExit, match="No user"):
        cli.main()


@pytest.mark.integration
def test_the_second_step_can_be_turned_off_and_on_for_the_site(world: World) -> None:
    client = world.admin(EMAIL)
    world.user("new@example.org", Role.GORONO_ADMIN, second_step=False)
    other = world.login("new@example.org")
    path = f"{API}/admin/settings/second-step"
    assert other.get(f"{API}/auth/me").json()["needs_second_step"] is True
    assert outcome(other.put(path, json={"required": False}))[1] == "second_step_setup_required"
    assert client.get(f"{API}/admin/settings").json() == {"second_step_required": True}

    # A stolen sign-in is not enough to turn it off.
    assert outcome(client.put(path, json={"required": False})) == (401, "second_step_required")
    wrong = client.put(path, json={"required": False, "code": "000000"})
    assert outcome(wrong) == (401, "second_step_invalid")
    assert outcome(sign_in(world)) == (401, "second_step_required")
    off = client.put(path, json={"required": False, "code": world.code(EMAIL)})
    assert off.json() == {"second_step_required": False}
    assert outcome(sign_in(world)) == (200, "")
    assert other.get(f"{API}/auth/me").json()["needs_second_step"] is False
    assert other.get(f"{API}/admin/users").status_code == 200

    assert client.put(path, json={"required": True}).json() == {"second_step_required": True}
    assert client.get(f"{API}/admin/users").status_code == 200
    assert other.get(f"{API}/auth/me").status_code == 401  # came in with the password alone
    assert outcome(sign_in(world)) == (401, "second_step_required")
    actions = [event.action for event in world.audit()]
    assert actions == ["user.second_step_optional", "user.second_step_required"]


@pytest.mark.integration
def test_only_administrators_change_the_settings(world: World) -> None:
    world.user("t@example.org", school=world.school())
    client = world.login("t@example.org")
    assert client.get(f"{API}/admin/settings").status_code == 403
    path = f"{API}/admin/settings/second-step"
    assert client.put(path, json={"required": False}).status_code == 403
