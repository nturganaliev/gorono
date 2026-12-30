import io
import sys
from uuid import uuid4

import pytest
from httpx2 import Response
from sqlalchemy import select

from app import cli
from app.main import create_app
from app.models import Place, School, User
from app.models.enums import Role, UserStatus
from tests.test_assignments import MINE, assign, publish
from tests.test_surveys import content, question
from tests.world import API, PASSWORD, World, link_token

pytestmark = pytest.mark.integration

SCHOOL = {"code": "n1", "name_ru": "Школа 1", "name_ky": "Мектеп 1"}


def test_every_admin_endpoint_is_closed_to_everyone_else(world: World) -> None:
    """Covers endpoints added later: the list comes from the API schema."""
    school = world.school()
    victim = world.user("victim@example.org", school=school)
    clients = {"anonymous": (world.client(), 401)}
    for role in (Role.TEACHER, Role.SCHOOL_DEPUTY, Role.SCHOOL_DIRECTOR):
        world.user(f"{role.lower()}@example.org", role, school)
        clients[role] = (world.login(f"{role.lower()}@example.org"), 403)
    world.user("pending@example.org", school=school, status=UserStatus.PENDING_APPROVAL)
    clients["pending"] = (world.login("pending@example.org"), 403)
    world.user("pendingadmin@example.org", Role.GORONO_ADMIN, status=UserStatus.PENDING_APPROVAL)
    clients["pending admin"] = (world.login("pendingadmin@example.org"), 403)

    world.user("newadmin@example.org", Role.GORONO_ADMIN, second_step=False)
    clients["admin without a second step"] = (world.login("newadmin@example.org"), 403)

    endpoints = [
        (path, method.upper())
        for path, methods in create_app().openapi()["paths"].items()
        if path.startswith(f"{API}/admin/")
        for method in methods
    ]
    assert len(endpoints) == 65
    for template, method in endpoints:
        path = template.format(
            user_id=victim.id,
            school_id=school.id,
            survey_id=uuid4(),
            category_id=uuid4(),
            number=1,
            assignment_id=uuid4(),
            response_id=uuid4(),
        )
        for name, (client, expected) in clients.items():
            response = client.request(method, path, json={})
            assert response.status_code == expected, (name, method, path)
    assert world.status("victim@example.org") == UserStatus.ACTIVE
    assert world.audit() == []


def test_user_cannot_change_own_role_or_school(world: World) -> None:
    school = world.school()
    user = world.user("a@example.org", school=school)
    client = world.login("a@example.org")
    data = {"role": "GORONO_ADMIN", "school_id": None}
    path = f"{API}/admin/users/{user.id}/membership"
    assert client.put(path, json=data).status_code == 403
    for method in ("PUT", "PATCH", "POST"):
        assert client.request(method, f"{API}/auth/me", json=data).status_code == 405
    assert client.get(f"{API}/auth/me").json()["membership"]["role"] == "TEACHER"


def test_suspension_acts_on_the_next_request(world: World) -> None:
    user = world.user("a@example.org", school=world.school())
    client, admin = world.login("a@example.org"), world.admin()
    assert admin.post(f"{API}/admin/users/{user.id}/suspend").status_code == 200
    assert client.get(f"{API}/auth/me").status_code == 401
    assert client.post(f"{API}/auth/refresh").status_code == 401
    data = {"email": "a@example.org", "password": PASSWORD}
    denied = world.client().post(f"{API}/auth/login", json=data)
    assert (denied.status_code, denied.json()["code"]) == (403, "account_suspended")
    # A wrong password must not reveal the account status.
    wrong = world.client().post(f"{API}/auth/login", json=data | {"password": "wrong"})
    assert wrong.json()["code"] == "invalid_credentials"

    assert admin.post(f"{API}/admin/users/{user.id}/unsuspend").json()["status"] == "ACTIVE"
    world.login("a@example.org")


def test_demoted_admin_loses_access_at_once(world: World) -> None:
    school = world.school()
    other = world.user("second@example.org", Role.GORONO_ADMIN)
    second, admin = world.login("second@example.org"), world.admin()
    assert second.get(f"{API}/admin/users").status_code == 200
    data = {"role": "TEACHER", "school_id": str(school.id)}
    assert admin.put(f"{API}/admin/users/{other.id}/membership", json=data).status_code == 200
    assert second.get(f"{API}/admin/users").status_code == 403


def test_reject_then_correct_the_mistake(world: World) -> None:
    user = world.user("a@example.org", school=world.school(), status=UserStatus.PENDING_APPROVAL)
    client, admin = world.login("a@example.org"), world.admin()
    path = f"{API}/admin/users/{user.id}"
    assert admin.post(f"{path}/reject").json()["status"] == "REJECTED"
    assert client.get(f"{API}/auth/me").status_code == 401
    assert admin.post(f"{path}/reject").json()["code"] == "wrong_status"
    assert admin.post(f"{path}/approve").json()["status"] == "ACTIVE"


@pytest.mark.parametrize("status", [UserStatus.ACTIVE, UserStatus.SUSPENDED])
def test_approval_needs_a_waiting_user(world: World, status: UserStatus) -> None:
    user = world.user("a@example.org", school=world.school(), status=status)
    response = world.admin().post(f"{API}/admin/users/{user.id}/approve")
    assert (response.status_code, response.json()["code"]) == (409, "wrong_status")


def test_membership_change_keeps_history_and_status(world: World) -> None:
    first, second = world.school("s1"), world.school("s2")
    active = world.user("a@example.org", school=first)
    pending = world.user("p@example.org", school=first, status=UserStatus.PENDING_APPROVAL)
    admin = world.admin()
    data = {"role": "SCHOOL_DEPUTY", "school_id": str(second.id)}
    for user, status in ((active, "ACTIVE"), (pending, "PENDING")):
        response = admin.put(f"{API}/admin/users/{user.id}/membership", json=data)
        membership = response.json()["membership"]
        assert membership["role"] == "SCHOOL_DEPUTY"
        assert membership["school"]["id"] == str(second.id)
        assert membership["status"] == status
    event = world.audit()[0]
    assert event.action == "user.membership_changed"
    assert event.details == {
        "from_role": "TEACHER",
        "to_role": "SCHOOL_DEPUTY",
        "from_school": str(first.id),
    }


def test_membership_needs_a_matching_school(world: World) -> None:
    archived = world.school(is_active=False)
    user = world.user("a@example.org", school=world.school("s2"))
    admin, path = world.admin(), f"{API}/admin/users/{user.id}/membership"
    assert admin.put(path, json={"role": "TEACHER"}).status_code == 422
    both = {"role": "GORONO_ADMIN", "school_id": str(archived.id)}
    assert admin.put(path, json=both).status_code == 422
    data = {"role": "TEACHER", "school_id": str(archived.id)}
    assert admin.put(path, json=data).json()["code"] == "school_unavailable"


def test_admin_cannot_act_on_own_account(world: World) -> None:
    admin = world.admin()
    own = admin.get(f"{API}/auth/me").json()["id"]
    response = admin.post(f"{API}/admin/users/{own}/suspend")
    assert response.json()["code"] == "own_account"
    assert admin.post(f"{API}/admin/users/{uuid4()}/suspend").status_code == 404


def test_school_lifecycle(world: World) -> None:
    admin = world.admin()
    created = admin.post(f"{API}/admin/schools", json=SCHOOL)
    assert created.status_code == 201
    path = f"{API}/admin/schools/{created.json()['id']}"
    duplicate = admin.post(f"{API}/admin/schools", json=SCHOOL)
    assert (duplicate.status_code, duplicate.json()["code"]) == (409, "school_code_taken")

    assert admin.put(path, json=SCHOOL | {"address": "ул. Манаса, 1"}).status_code == 200
    assert len(world.client().get(f"{API}/schools").json()) == 1
    assert admin.put(path, json=SCHOOL | {"is_active": False}).json()["is_active"] is False
    assert world.client().get(f"{API}/schools").json() == []
    assert len(admin.get(f"{API}/admin/schools").json()) == 1
    events = admin.get(f"{API}/admin/audit-events").json()["items"]
    assert [e["action"] for e in events] == ["school.archived", "school.updated", "school.created"]
    assert events[0]["actor_name"] == "Иванова Айгуль"
    assert events[0]["subject_name_ky"] == "Мектеп 1"


def test_user_search_filters_and_pages(world: World) -> None:
    first, second = world.school("s1"), world.school("s2")
    for number in range(5):
        world.user(f"t{number}@example.org", school=first)
    world.user("d_1@example.org", Role.SCHOOL_DIRECTOR, second)
    admin = world.admin()

    def emails(**params: str | int) -> list[str]:
        items = admin.get(f"{API}/admin/users", params=params).json()["items"]
        return [item["email"] for item in items]

    assert len(emails()) == 7
    assert emails(role="SCHOOL_DIRECTOR") == ["d_1@example.org"]
    assert emails(school_id=str(second.id)) == ["d_1@example.org"]
    assert emails(q="ИВАНОВА t3") == ["t3@example.org"]
    assert emails(q="_") == ["d_1@example.org"]
    assert emails(status="SUSPENDED") == []

    seen = []
    for number in range(1, 5):
        page = admin.get(f"{API}/admin/users", params={"limit": 2, "page": number}).json()
        assert (page["total"], page["page"]) == (7, number)
        seen += [item["email"] for item in page["items"]]
    assert len(set(seen)) == len(seen) == 7
    # Past the end comes the last page; nothing found is one empty page.
    page = admin.get(f"{API}/admin/users", params={"limit": 2, "page": 9}).json()
    assert (page["page"], [item["email"] for item in page["items"]]) == (4, seen[-1:])
    empty = admin.get(f"{API}/admin/users", params={"q": "nobody"}).json()
    assert empty == {"items": [], "total": 0, "page": 1}
    for bad in ({"page": 0}, {"limit": 101}):
        assert admin.get(f"{API}/admin/users", params=bad).status_code == 422


def test_users_are_found_by_the_place_of_their_school(world: World) -> None:
    def place(name: str, parent: Place | None = None) -> Place:
        found = Place(name_ru=name, name_ky=name, parent_id=parent.id if parent else None)
        world.session.add(found)
        world.session.commit()
        return found

    oblast = place("Тестовая область")
    district, city = place("Тестовый район", oblast), place("Тестовый город", oblast)
    village = place("Тестовое село", district)
    for code, at in {"v": village, "d": district, "c": city, "none": None}.items():
        school = world.school(code)
        school.place_id = at.id if at else None
        world.user(f"{code}@example.org", school=school)
    admin = world.admin()

    def found(at: Place, **params: str) -> set[str]:
        params |= {"place_id": str(at.id)}
        items = admin.get(f"{API}/admin/users", params=params).json()["items"]
        return {item["email"].split("@")[0] for item in items}

    assert found(oblast) == {"v", "d", "c"}
    assert found(district) == {"v", "d"}
    assert found(village) == {"v"}
    assert found(district, role="SCHOOL_DIRECTOR") == set()


def test_a_school_has_one_director(world: World) -> None:
    one, two = world.school("s1"), world.school("s2")
    head = world.user("head@example.org", Role.SCHOOL_DIRECTOR, one)
    teacher = world.user("t@example.org", Role.TEACHER, one)
    waiting = world.user("w@example.org", Role.SCHOOL_DIRECTOR, one, UserStatus.PENDING_APPROVAL)
    admin = world.admin()
    base = f"{API}/admin/users"

    def become(user: User, role: str, school: School) -> Response:
        body = {"role": role, "school_id": str(school.id)}
        return admin.put(f"{base}/{user.id}/membership", json=body)

    new = {
        "last_name": "Новая",
        "first_name": "Анна",
        "email": "new@example.org",
        "role": "SCHOOL_DIRECTOR",
        "school_id": str(one.id),
        "locale": "ru",
    }

    def refused() -> None:
        for response in (
            become(teacher, "SCHOOL_DIRECTOR", one),
            admin.post(f"{base}/{waiting.id}/approve"),
            admin.post(base, json=new),
            admin.post(f"{base}/with-password", json={**new, "change_at_login": True}),
        ):
            assert response.status_code == 409, response.text
            assert response.json()["code"] == "director_taken"
            assert response.json()["details"] == {"name": "Иванова Айгуль"}

    refused()
    # A blocked director still holds the position.
    assert admin.post(f"{base}/{head.id}/suspend").status_code == 200
    refused()
    assert admin.post(f"{base}/{head.id}/unsuspend").status_code == 200

    # Another school is free, and so is this one once its director has another position.
    assert become(teacher, "SCHOOL_DIRECTOR", two).status_code == 200
    assert become(head, "TEACHER", one).status_code == 200
    assert admin.post(f"{base}/{waiting.id}/approve").status_code == 200
    assert become(head, "SCHOOL_DIRECTOR", one).json()["code"] == "director_taken"


def test_cli_creates_only_the_first_admin(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def run(email: str, password: str) -> None:
        names = ["--last-name", "Админ", "--first-name", "Первый"]
        monkeypatch.setattr(sys, "argv", ["cli", "create-admin", "--email", email, *names])
        monkeypatch.setattr(sys, "stdin", io.StringIO(password + "\n"))
        cli.main()

    with pytest.raises(SystemExit) as error:
        run("first@example.org", "short-pw")
    assert "short-pw" not in str(error.value)
    run("first@example.org", PASSWORD)
    assert PASSWORD not in capsys.readouterr().out
    answer = world.login("first@example.org").get(f"{API}/admin/users")
    assert answer.json()["code"] == "second_step_setup_required"
    with pytest.raises(SystemExit):
        run("second@example.org", PASSWORD)

    # Nobody else changes this account, in any way.
    first = world.session.scalars(select(User).where(User.is_first_admin)).one()
    path = f"{API}/admin/users/{first.id}"
    admin = world.admin(answers=True)
    assert admin.get(path).json()["is_first_admin"] is True
    details = {"last_name": "Новая", "first_name": "Айгуль", "email": "first@example.org"}
    for answer in (
        admin.put(f"{path}/details", json=details),
        admin.put(f"{path}/membership", json={"role": "TEACHER", "school_id": str(uuid4())}),
        admin.put(f"{path}/second-step", json={"on": True}),
        admin.put(f"{path}/answers-access", json={"allowed": False}),
        admin.post(f"{path}/password-reset"),
        admin.post(f"{path}/temporary-password", json={}),
        admin.post(f"{path}/suspend"),
        admin.delete(path),
    ):
        assert (answer.status_code, answer.json()["code"]) == (409, "first_admin")

    monkeypatch.setattr(sys, "argv", ["cli", "set-password", "--email", "First@example.org"])
    monkeypatch.setattr(sys, "stdin", io.StringIO("another long password\n"))
    cli.main()
    world.login("first@example.org", "another long password")


def test_an_administrator_sends_a_password_reset(world: World) -> None:
    user = world.user("a@example.org", school=world.school())
    client, admin = world.login("a@example.org"), world.admin()
    path = f"{API}/admin/users/{user.id}/password-reset"
    answer = admin.post(path)
    assert answer.status_code == 200
    assert "token" not in answer.text
    message = world.deliver()
    assert message["To"] == "a@example.org"
    world.login("a@example.org")  # the old password works until a new one is chosen

    data = {"token": link_token(message), "password": "a brand new password"}
    assert world.client().post(f"{API}/auth/password/reset", json=data).status_code == 204
    assert client.get(f"{API}/auth/me").status_code == 401
    world.login("a@example.org", "a brand new password")
    actions = [event.action for event in world.audit()]
    assert actions == ["user.password_reset_sent", "user.password_reset"]

    admin.post(f"{API}/admin/users/{user.id}/suspend")
    assert admin.post(path).json()["code"] == "wrong_status"
    own = admin.get(f"{API}/auth/me").json()["id"]
    answer = admin.post(f"{API}/admin/users/{own}/password-reset")
    assert answer.json()["code"] == "own_account"
    assert world.queued == []


def test_correcting_an_email_moves_the_account_to_it(world: World) -> None:
    user = world.user("typo@example.org", school=world.school())
    admin = world.admin()
    path = f"{API}/admin/users/{user.id}"
    admin.post(f"{path}/password-reset")
    old_link = link_token(world.deliver())

    names = {"last_name": "Асанова", "first_name": "Айгүл"}
    data = names | {"email": "Right@Example.org"}
    assert admin.put(f"{path}/details", json=data).json()["email"] == "right@example.org"
    message = world.deliver()
    assert message["To"] == "right@example.org"
    assert "/ru/login" in message.get_content()
    reset = {"token": old_link, "password": "a brand new password"}
    assert world.client().post(f"{API}/auth/password/reset", json=reset).status_code == 400
    world.login("right@example.org")

    event = world.audit()[-1]
    assert event.action == "user.details_changed"
    assert event.details == {"fields": ["last_name", "first_name", "email"]}
    assert admin.put(f"{path}/details", json=data).status_code == 200  # nothing to change
    assert len(world.audit()) == 2
    assert world.queued == []


def test_an_invitation_follows_the_corrected_address(world: World) -> None:
    school, admin = world.school(), world.admin()
    names = {"last_name": "Асанов", "first_name": "Бакыт"}
    data = names | {"email": "typo@example.org", "role": "TEACHER", "school_id": str(school.id)}
    user_id = admin.post(f"{API}/admin/users", json=data | {"locale": "ru"}).json()["id"]
    first = link_token(world.deliver())
    path = f"{API}/admin/users/{user_id}/details"
    assert admin.put(path, json=names | {"email": "right@example.org"}).status_code == 200
    message = world.deliver()
    assert message["To"] == "right@example.org"
    for token, status in ((first, 400), (link_token(message), 204)):
        body = {"token": token, "password": "a brand new password"}
        answer = world.client().post(f"{API}/auth/password/reset", json=body)
        assert answer.status_code == status


def test_which_details_cannot_be_corrected(world: World) -> None:
    user = world.user("a@example.org", school=world.school())
    other = world.user("other@example.org", Role.GORONO_ADMIN)
    admin = world.admin()

    def correct(user_id: object, email: str) -> tuple[int, str | None]:
        data = {"last_name": "Новая", "first_name": "Айгуль", "email": email}
        answer = admin.put(f"{API}/admin/users/{user_id}/details", json=data)
        return answer.status_code, answer.json().get("code")

    assert correct(user.id, "other@example.org") == (409, "email_taken")
    assert correct(other.id, "moved@example.org") == (200, None)
    own = admin.get(f"{API}/auth/me").json()["id"]
    assert correct(own, "mine@example.org") == (409, "own_account")


def test_the_email_of_someone_who_sees_answers_needs_the_same_access(world: World) -> None:
    keeper = world.admin("keeper@example.org", answers=True)
    keeper_id = keeper.get(f"{API}/auth/me").json()["id"]
    path = f"{API}/admin/users/{keeper_id}/details"
    data = {"last_name": "Иванова", "first_name": "Айгуль", "email": "mine@example.org"}
    plain = world.admin("plain@example.org")
    # Otherwise the way to the answers would be: change the email, reset the password.
    answer = plain.put(path, json=data)
    assert (answer.status_code, answer.json()["code"]) == (403, "answers_email")
    assert plain.put(path, json=data | {"email": "keeper@example.org"}).status_code == 200
    second = world.admin("second@example.org", answers=True)
    assert second.put(path, json=data).json()["email"] == "mine@example.org"


@pytest.mark.parametrize("role", [Role.GORONO_ADMIN, Role.SCHOOL_DIRECTOR, Role.TEACHER])
def test_everyone_corrects_their_own_name_and_email(world: World, role: Role) -> None:
    school = None if role == Role.GORONO_ADMIN else world.school()
    world.user("me@example.org", role, school)
    client = world.login("me@example.org")
    path = f"{API}/auth/me/details"
    name = {"last_name": "Асанова", "first_name": "Айгүл", "middle_name": ""}
    data = name | {"email": "me@example.org"}
    for extra in ({"role": "GORONO_ADMIN"}, {"school_id": str(uuid4())}):
        assert client.put(path, json=data | extra).status_code == 422
    saved = client.put(path, json=data)  # the name alone takes no password
    assert (saved.status_code, saved.json()["last_name"]) == (200, "Асанова")
    assert world.queued == []

    moved = name | {"email": "New@Example.org"}
    for wrong in ({}, {"current_password": "not my password"}):
        answer = client.put(path, json=moved | wrong)
        assert (answer.status_code, answer.json()["code"]) == (400, "current_password_wrong")
    world.user("taken@example.org", Role.GORONO_ADMIN)
    password = {"current_password": PASSWORD}
    taken = client.put(path, json=name | {"email": "taken@example.org"} | password)
    assert (taken.status_code, taken.json()["code"]) == (409, "email_taken")
    saved = client.put(path, json=moved | password)
    assert saved.json()["email"] == "new@example.org"
    assert saved.json()["membership"]["role"] == role
    assert world.deliver()["To"] == "new@example.org"
    world.login("new@example.org")
    event = world.audit()[-1]
    assert (event.action, event.details) == ("user.details_changed", {"fields": ["email"]})


def test_who_cannot_correct_their_own_details(world: World) -> None:
    data = {"last_name": "Асанова", "first_name": "Айгүл", "email": "p@example.org"}
    path = f"{API}/auth/me/details"
    assert world.client().put(path, json=data).status_code == 401
    world.user("p@example.org", school=world.school(), status=UserStatus.PENDING_APPROVAL)
    answer = world.login("p@example.org").put(path, json=data)
    assert answer.json()["code"] == "account_not_active"


def test_deleting_a_school_takes_its_people_and_answers(world: World) -> None:
    admin, school, other = world.admin(), world.school(), world.school("s2")
    teacher = world.user("t@example.org", Role.TEACHER, school)
    moved = world.user("moved@example.org", Role.TEACHER, school)
    item = question()
    survey = publish(admin, content(item), code="named")
    here = assign(admin, survey, school_ids=[str(school.id)], roles=["TEACHER"])
    for email in ("t@example.org", "moved@example.org"):
        body = {"attempt": 1, "answers": {item["id"]: "Хорошо"}}
        sent = world.login(email).post(f"{MINE}/{here['id']}/submit", json=body)
        assert sent.status_code == 204, sent.text
    data = {"role": "TEACHER", "school_id": str(other.id)}
    assert admin.put(f"{API}/admin/users/{moved.id}/membership", json=data).is_success

    path = f"{API}/admin/schools"
    assert {s["id"]: s["staff_count"] for s in admin.get(path).json()} == {
        str(school.id): 1,
        str(other.id): 1,
    }
    client = world.login("t@example.org")
    assert admin.delete(f"{path}/{school.id}").status_code == 204
    assert admin.delete(f"{path}/{school.id}").status_code == 404
    assert client.get(f"{API}/auth/me").status_code == 401
    assert admin.get(f"{API}/admin/users/{teacher.id}").status_code == 404
    event = world.audit()[-1]
    assert (event.action, event.details) == ("school.deleted", {"code": "s1", "people": 1})
    assert admin.get(f"{API}/admin/audit-events").status_code == 200

    # Whoever had moved away stays, with the answer.
    left = admin.get(f"{API}/admin/assignments?survey_id={survey}").json()[0]
    assert (left["recipients"], left["submitted"]) == (1, 1)
    # The survey was for this school only, and does not go to all schools now.
    world.user("new@example.org", Role.TEACHER, other, status=UserStatus.PENDING_APPROVAL)
    new = admin.get(f"{API}/admin/users?q=new@").json()["items"][0]["id"]
    assert admin.post(f"{API}/admin/users/{new}/approve").is_success
    left = admin.get(f"{API}/admin/assignments?survey_id={survey}").json()[0]
    assert left["recipients"] == 1


def test_an_administrator_with_a_past_can_be_deleted(world: World) -> None:
    admin, other = world.admin(), world.admin("other@example.org")
    survey = publish(other, code="theirs")
    other_id = other.get(f"{API}/auth/me").json()["id"]
    assert admin.delete(f"{API}/admin/users/{other_id}").status_code == 204
    assert other.get(f"{API}/auth/me").status_code == 401
    assert admin.get(f"{API}/admin/surveys/{survey}").status_code == 200
    log = admin.get(f"{API}/admin/audit-events").json()["items"]
    assert any(e["actor_user_id"] == other_id and e["actor_name"] is None for e in log)


@pytest.mark.parametrize("change", [True, False])
def test_a_temporary_password_replaces_the_old_one(world: World, change: bool) -> None:
    admin, school = world.admin(), world.school()
    teacher = world.user("t@example.org", Role.TEACHER, school)
    old = world.login("t@example.org")
    path = f"{API}/admin/users/{teacher.id}/temporary-password"
    answer = admin.post(path, json={"change_at_login": change})
    assert (answer.status_code, answer.headers["cache-control"]) == (200, "no-store")
    password = answer.json()["password"]
    assert old.get(f"{API}/auth/me").status_code == 401
    wrong = {"email": "t@example.org", "password": PASSWORD}
    assert world.client().post(f"{API}/auth/login", json=wrong).status_code == 401
    event = world.audit()[-1]
    assert (event.action, event.details) == (
        "user.temporary_password_set",
        {"change_at_login": change},
    )

    client = world.login("t@example.org", password)
    assert client.get(f"{API}/auth/me").json()["must_change_password"] is change
    work = client.get(f"{API}/assignments")
    if not change:
        assert work.status_code == 200
        return
    assert (work.status_code, work.json()["code"]) == (403, "password_change_required")
    path = f"{API}/auth/password/change"
    same = client.post(path, json={"current_password": password, "password": password})
    assert (same.status_code, same.json()["code"]) == (422, "password_same")
    own = {"current_password": password, "password": "my own password"}
    changed = client.post(path, json=own).json()
    assert changed["user"]["must_change_password"] is False
    assert world.login("t@example.org", "my own password").get(f"{API}/assignments").is_success


def test_who_cannot_get_a_temporary_password(world: World) -> None:
    admin, school = world.admin(), world.school()
    other = world.user("other@example.org", Role.GORONO_ADMIN)
    blocked = world.user("b@example.org", school=school, status=UserStatus.SUSPENDED)
    me = admin.get(f"{API}/auth/me").json()["id"]
    for user_id, code in (
        (other.id, "administrator_password"),
        (blocked.id, "wrong_status"),
        (me, "own_account"),
    ):
        answer = admin.post(f"{API}/admin/users/{user_id}/temporary-password", json={})
        assert (answer.status_code, answer.json()["code"]) == (409, code)


def test_a_link_also_ends_a_temporary_password(world: World) -> None:
    admin, school = world.admin(), world.school()
    teacher = world.user("t@example.org", Role.TEACHER, school)
    path = f"{API}/admin/users/{teacher.id}"
    assert admin.post(f"{path}/temporary-password", json={}).is_success
    admin.post(f"{path}/password-reset")
    own = {"token": link_token(world.deliver()), "password": "my own password"}
    assert world.client().post(f"{API}/auth/password/reset", json=own).status_code == 204
    assert world.login("t@example.org", "my own password").get(f"{API}/assignments").is_success


def test_an_administrator_lets_in_someone_whose_letter_never_came(world: World) -> None:
    admin = world.admin()
    world.register(world.school())
    token = link_token(world.deliver())
    user_id = admin.get(f"{API}/admin/users?q=new@").json()["items"][0]["id"]
    path = f"{API}/admin/users/{user_id}"

    moved = {"last_name": "Аманов", "first_name": "Бек", "email": "fixed@example.org"}
    assert admin.put(f"{path}/details", json=moved).status_code == 200
    message = world.deliver()
    assert message["To"] == "fixed@example.org"
    assert "verify-email" in message.get_content()

    assert admin.post(f"{path}/approve").json()["status"] == "ACTIVE"
    assert world.audit()[-1].details["email_confirmed"] is False
    for old in (token, link_token(message)):
        data = {"token": old, "password": PASSWORD}
        assert world.client().post(f"{API}/auth/verify-email", json=data).status_code == 400
    password = admin.post(f"{path}/temporary-password", json={}).json()["password"]
    assert world.login("fixed@example.org", password).get(f"{API}/auth/me").status_code == 200
    role = {"role": "GORONO_ADMIN"}
    assert admin.put(f"{path}/membership", json=role).status_code == 200


@pytest.mark.parametrize("status", [UserStatus.EMAIL_UNVERIFIED, UserStatus.PENDING_APPROVAL])
def test_a_new_password_lets_in_someone_who_waits(world: World, status: UserStatus) -> None:
    admin, school = world.admin(), world.school()
    for email in ("a@example.org", "b@example.org"):
        world.user(email, Role.TEACHER, school, status=status)
    ids = {u["email"]: u["id"] for u in admin.get(f"{API}/admin/users").json()["items"]}

    path = f"{API}/admin/users/{ids['a@example.org']}"
    password = admin.post(f"{path}/temporary-password", json={}).json()["password"]
    me = world.login("a@example.org", password).get(f"{API}/auth/me").json()
    assert (me["status"], me["membership"]["status"]) == ("ACTIVE", "ACTIVE")
    actions = [event.action for event in world.audit()][-2:]
    assert sorted(actions) == ["user.approved", "user.temporary_password_set"]

    # The link: an invitation until the mailbox has been confirmed.
    path = f"{API}/admin/users/{ids['b@example.org']}"
    way = "invite" if status == UserStatus.EMAIL_UNVERIFIED else "password-reset"
    assert admin.post(f"{path}/{way}").is_success
    own = {"token": link_token(world.deliver()), "password": "my own password"}
    assert world.client().post(f"{API}/auth/password/reset", json=own).status_code == 204
    assert world.login("b@example.org", "my own password").get(f"{API}/auth/me").is_success
