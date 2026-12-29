from typing import Any

import pytest

from app.models.enums import Role, UserStatus
from app.services import mail
from tests.test_assignments import assign, publish, recipients
from tests.world import API, PASSWORD, World, link_token

pytestmark = pytest.mark.integration

EMAIL = "new@example.org"
USERS = f"{API}/admin/users"


def person(school_id: object, **extra: Any) -> dict[str, Any]:
    data = {
        "email": EMAIL,
        "last_name": "Асанов",
        "first_name": "Бакыт",
        "role": "SCHOOL_DIRECTOR",
        "school_id": str(school_id) if school_id else None,
        "locale": "ky",
    }
    return data | extra


def choose_password(world: World, token: str, password: str = PASSWORD) -> int:
    data = {"token": token, "password": password}
    return world.client().post(f"{API}/auth/password/reset", json=data).status_code


def test_an_invited_person_chooses_a_password_and_starts_work(world: World) -> None:
    school, admin = world.school(), world.admin()
    invited = admin.post(USERS, json=person(school.id, email="New@Example.org"))
    assert invited.status_code == 201, invited.text
    body = invited.json()
    assert (body["email"], body["status"], body["is_invited"]) == (EMAIL, "ACTIVE", True)

    message = world.deliver()
    assert message["To"] == EMAIL
    assert "/ky/reset-password#" in message.get_content()
    token = link_token(message)
    assert choose_password(world, token) == 204
    assert choose_password(world, token, "another password") == 400  # works once

    client = world.login(EMAIL)
    assert client.get(f"{API}/auth/me").json()["is_invited"] is False
    assert client.get(f"{API}/school/staff").status_code == 200
    event = next(e for e in world.audit() if e.action == "user.invited")
    assert event.details == {"role": "SCHOOL_DIRECTOR"}


def test_a_new_invitation_can_be_sent_until_one_is_accepted(world: World) -> None:
    school, admin = world.school(), world.admin()
    user_id = admin.post(USERS, json=person(school.id)).json()["id"]
    first = link_token(world.deliver())
    assert admin.post(f"{USERS}/{user_id}/invite").status_code == 200
    second = link_token(world.deliver())
    assert choose_password(world, second) == 204
    assert choose_password(world, first) == 400  # the older link ends too
    again = admin.post(f"{USERS}/{user_id}/invite")
    assert (again.status_code, again.json()["code"]) == (409, "wrong_status")


def test_an_invited_person_can_enter_with_a_temporary_password(world: World) -> None:
    school, admin = world.school(), world.admin()
    path = f"{USERS}/{admin.post(USERS, json=person(school.id)).json()['id']}"
    invitation = link_token(world.deliver())
    password = admin.post(f"{path}/temporary-password", json={}).json()["password"]
    assert choose_password(world, invitation) == 400  # the letter may lie in a wrong mailbox
    waiting = admin.get(path).json()
    assert (waiting["is_invited"], waiting["can_be_deleted"]) == (True, True)
    assert admin.get(f"{API}/admin/overview").json()["invited"] == 1

    client = world.login(EMAIL, password)
    own = {"current_password": password, "password": "my own password"}
    assert client.post(f"{API}/auth/password/change", json=own).is_success
    entered = admin.get(path).json()
    assert (entered["is_invited"], entered["can_be_deleted"]) == (False, False)
    assert admin.get(f"{API}/admin/overview").json()["invited"] == 0
    assert admin.delete(path).status_code == 409

    # The address itself is still not proved.
    admin_role = {"role": "GORONO_ADMIN"}
    refused = admin.put(f"{path}/membership", json=admin_role)
    assert (refused.status_code, refused.json()["code"]) == (409, "invitation_pending")
    assert admin.post(f"{path}/password-reset").is_success
    assert choose_password(world, link_token(world.deliver())) == 204
    assert admin.put(f"{path}/membership", json=admin_role).status_code == 200


def test_an_expired_invitation_is_replaced_by_forgot_password(world: World) -> None:
    world.admin().post(USERS, json=person(world.school().id))
    world.queued.clear()
    world.client().post(f"{API}/auth/password/forgot", json={"email": EMAIL})
    assert choose_password(world, link_token(world.deliver())) == 204
    assert world.login(EMAIL).get(f"{API}/auth/me").json()["is_invited"] is False


def test_a_blocked_account_gets_no_late_invitation(world: World) -> None:
    admin = world.admin()
    user_id = admin.post(USERS, json=person(world.school().id)).json()["id"]
    assert admin.post(f"{USERS}/{user_id}/suspend").status_code == 200
    [delivery_id] = world.queued
    mail.deliver(world.session, delivery_id, world.inbox.append)
    assert world.inbox == []


@pytest.mark.parametrize(
    "status", [UserStatus.ACTIVE, UserStatus.PENDING_APPROVAL, UserStatus.SUSPENDED]
)
def test_an_existing_account_is_never_taken_over(world: World, status: UserStatus) -> None:
    school, admin = world.school(), world.admin()
    world.user(EMAIL, school=school, status=status)
    answer = admin.post(USERS, json=person(school.id))
    assert (answer.status_code, answer.json()["code"]) == (409, "email_taken")
    assert world.status(EMAIL) == status
    assert world.queued == []


def test_an_unconfirmed_registration_loses_its_password(world: World) -> None:
    """Whoever registered this address never proved it is theirs."""
    school, admin = world.school(), world.admin()
    world.register(school, EMAIL)
    old = link_token(world.deliver())
    assert admin.post(USERS, json=person(school.id)).status_code == 201
    login = world.client().post(f"{API}/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert login.status_code == 401
    data = {"token": old, "password": PASSWORD}
    assert world.client().post(f"{API}/auth/verify-email", json=data).status_code == 400


def test_nobody_becomes_administrator_before_accepting(world: World) -> None:
    school, admin = world.school(), world.admin()
    answer = admin.post(USERS, json=person(None, role="GORONO_ADMIN"))
    assert answer.status_code == 422
    user_id = admin.post(USERS, json=person(school.id)).json()["id"]
    path = f"{USERS}/{user_id}/membership"
    answer = admin.put(path, json={"role": "GORONO_ADMIN"})
    assert (answer.status_code, answer.json()["code"]) == (409, "invitation_pending")
    assert choose_password(world, link_token(world.deliver())) == 204
    assert admin.put(path, json={"role": "GORONO_ADMIN"}).status_code == 200


def test_the_school_must_be_open_and_match_the_role(world: World) -> None:
    admin, closed = world.admin(), world.school("closed", is_active=False)
    assert admin.post(USERS, json=person(closed.id)).json()["code"] == "school_unavailable"
    assert admin.post(USERS, json=person(None)).status_code == 422
    specialist = person(None, role=Role.DEVELOPMENT_SPECIALIST)
    assert admin.post(USERS, json=specialist).status_code == 201


def test_only_an_account_nobody_entered_can_be_deleted(world: World) -> None:
    school, admin = world.school(), world.admin()
    first = assign(admin, publish(admin, code="open"), roles=["TEACHER"])
    teacher = person(school.id, role="TEACHER")
    invited = admin.post(USERS, json=teacher).json()
    assert invited["can_be_deleted"] is True
    path = f"{USERS}/{invited['id']}"
    assert recipients(world, first) == {"new"}  # asked, but has not answered
    assert admin.delete(path).status_code == 204
    assert admin.get(path).status_code == 404
    assert recipients(world, first) == set()
    event = world.audit()[-1]
    assert (event.action, event.details) == ("user.deleted", {"role": "TEACHER"})

    # The address is free again. A survey that has ended keeps everybody who was asked.
    path = f"{USERS}/{admin.post(USERS, json=teacher).json()['id']}"
    closed = {"status": "CLOSED", "due_at": None}
    assert admin.put(f"{API}/admin/assignments/{first['id']}", json=closed).is_success
    refused = admin.delete(path)
    assert (refused.status_code, refused.json()["code"]) == (409, "user_has_history")

    entered = world.user("t@example.org", Role.TEACHER, school)
    assert admin.delete(f"{USERS}/{entered.id}").status_code == 409
    me = admin.get(f"{API}/auth/me").json()["id"]
    assert admin.delete(f"{USERS}/{me}").json()["code"] == "own_account"
