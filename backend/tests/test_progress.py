from datetime import timedelta
from email.message import EmailMessage
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.core.security import now
from app.models import Notification, School, User
from app.models.enums import Role, UserStatus
from app.services import notifications
from app.workers.celery_app import celery_app
from tests.test_assignments import ADMIN, MINE, assign, publish
from tests.test_surveys import Json, content, question
from tests.world import API, World

pytestmark = pytest.mark.integration
SCHOOL = f"{API}/school"
SECRET = "секретный ответ"  # noqa: S105


def names(people: list[Json]) -> dict[str, str]:
    return {p["first_name"]: p["progress"] for p in people}


def person(
    world: World,
    name: str,
    role: Role,
    school: School | None,
    status: UserStatus = UserStatus.ACTIVE,
) -> User:
    user = world.user(f"{name}@example.org", role, school, status)
    user.first_name = name
    world.session.commit()
    return user


def answer(world: World, name: str, assignment: Json, item: Json) -> None:
    body = {"attempt": 1, "answers": {item["id"]: SECRET}}
    client = world.login(f"{name}@example.org")
    assert client.post(f"{MINE}/{assignment['id']}/submit", json=body).status_code == 204


def two_schools(world: World) -> tuple[School, School]:
    one, two = world.school("s1"), world.school("s2")
    for number, school in ((1, one), (2, two)):
        person(world, f"director{number}", Role.SCHOOL_DIRECTOR, school)
        person(world, f"deputy{number}", Role.SCHOOL_DEPUTY, school)
        person(world, f"teacher{number}", Role.TEACHER, school)
    person(world, "organizer1", Role.SCHOOL_ORGANIZER, one)
    person(world, "centre", Role.DEVELOPMENT_SPECIALIST, None)
    return one, two


@pytest.mark.parametrize("mode", ["IDENTIFIED", "ANONYMOUS"])
def test_leaders_see_progress_of_their_own_people_only(world: World, mode: str) -> None:
    admin, (one, two) = world.admin(), two_schools(world)
    item = question()
    id_ = publish(admin, content(item), anonymity_mode=mode)
    given = assign(admin, id_, school_ids=[str(one.id), str(two.id)])
    other = assign(admin, id_, school_ids=[str(two.id)])
    answer(world, "teacher1", given, item)
    answer(world, "teacher2", given, item)
    director, deputy = (world.login(f"{n}1@example.org") for n in ("director", "deputy"))
    path = f"{SCHOOL}/assignments/{given['id']}"

    seen = director.get(path)
    assert names(seen.json()["people"]) == {
        "director1": "ASSIGNED",
        "deputy1": "ASSIGNED",
        "teacher1": "SUBMITTED",
        "organizer1": "ASSIGNED",
    }
    assert names(deputy.get(path).json()["people"]) == {"teacher1": "SUBMITTED"}
    for client, counts in ((director, (4, 1)), (deputy, (1, 1))):
        listed = client.get(f"{SCHOOL}/assignments").json()
        assert [(a["id"], a["recipients"], a["submitted"]) for a in listed] == [
            (given["id"], *counts)
        ]
        assert client.get(f"{SCHOOL}/assignments/{other['id']}").status_code == 404
        assert client.post(f"{SCHOOL}/assignments/{other['id']}/remind").status_code == 404
        assert client.get(f"{SCHOOL}/assignments/{uuid4()}").status_code == 404
        # No route leads to an answer, not even the respondent's own ones.
        assert client.get(f"{MINE}/{given['id']}/responses/1").status_code == 404
        for url in (path, f"{SCHOOL}/assignments", f"{SCHOOL}/staff"):
            assert SECRET not in client.get(url).text
            assert "answers" not in client.get(url).text
            assert "submitted_at" not in client.get(url).text
    staff = {
        p["first_name"]: (p["recipients"], p["submitted"])
        for p in director.get(f"{SCHOOL}/staff").json()
    }
    assert staff["teacher1"] == (1, 1)
    assert staff.keys() == {"director1", "deputy1", "teacher1", "organizer1"}
    assert [p["first_name"] for p in deputy.get(f"{SCHOOL}/staff").json()] == ["teacher1"]


def test_only_active_leaders_have_a_school_view(world: World) -> None:
    admin, (one, _) = world.admin(), two_schools(world)
    given = assign(admin, publish(admin), school_ids=[str(one.id)])
    person(world, "wait", Role.SCHOOL_DIRECTOR, one, UserStatus.PENDING_APPROVAL)
    clients = [
        (world.client(), 401),
        (world.login("wait@example.org"), 403),
        (world.login("teacher1@example.org"), 403),
        (world.login("organizer1@example.org"), 403),
        (world.login("centre@example.org"), 403),
        (admin, 403),
    ]
    path = f"{SCHOOL}/assignments/{given['id']}"
    for client, status in clients:
        for url in (f"{SCHOOL}/staff", f"{SCHOOL}/assignments", path):
            assert client.get(url).status_code == status, url
        assert client.post(f"{path}/remind").status_code == status


def test_transferred_and_suspended_people_leave_the_school_view(world: World) -> None:
    admin, (one, two) = world.admin(), two_schools(world)
    given = assign(admin, publish(admin), school_ids=[str(one.id)])
    mover = person(world, "mover", Role.TEACHER, one, UserStatus.PENDING_APPROVAL)
    path = f"{SCHOOL}/assignments/{given['id']}"
    old, new = (world.login(f"director{n}@example.org") for n in (1, 2))
    admin.post(f"{API}/admin/users/{mover.id}/approve")
    assert "mover" in names(old.get(path).json()["people"])

    admin.put(
        f"{API}/admin/users/{mover.id}/membership",
        json={"role": "TEACHER", "school_id": str(two.id)},
    )
    assert "mover" not in names(old.get(path).json()["people"])
    # The new director sees the person, but not what the previous school asked of them.
    assert new.get(path).status_code == 404
    staff = {p["first_name"]: p["recipients"] for p in new.get(f"{SCHOOL}/staff").json()}
    assert staff["mover"] == 0

    teacher = world.session.scalars(select(User).where(User.first_name == "teacher1")).one()
    admin.post(f"{API}/admin/users/{teacher.id}/suspend")
    assert "teacher1" not in names(old.get(path).json()["people"])


def test_gorono_sees_progress_by_school(world: World) -> None:
    admin, (_, two) = world.admin(), two_schools(world)
    item = question()
    given = assign(
        admin, publish(admin, content(item)), roles=["TEACHER", "DEVELOPMENT_SPECIALIST"]
    )
    answer(world, "teacher2", given, item)
    path = f"{ADMIN}/{given['id']}"
    rows = admin.get(f"{path}/schools").json()
    assert [(r["school"] and r["school"]["name_ky"], r["submitted"]) for r in rows] == [
        ("s1", 0),
        ("s2", 1),
        (None, 0),
    ]
    people = admin.get(f"{path}/people", params={"school_id": str(two.id)})
    assert names(people.json()["people"]) == {"teacher2": "SUBMITTED"}
    assert SECRET not in people.text
    assert names(admin.get(f"{path}/people").json()["people"]) == {"centre": "ASSIGNED"}
    assert admin.get(f"{ADMIN}/{uuid4()}/schools").status_code == 404


def test_started_is_shown_without_the_draft(world: World) -> None:
    admin, (one, _) = world.admin(), two_schools(world)
    item = question()
    given = assign(admin, publish(admin, content(item)), school_ids=[str(one.id)])
    body = {"attempt": 1, "answers": {item["id"]: SECRET}}
    teacher = world.login("teacher1@example.org")
    assert teacher.put(f"{MINE}/{given['id']}/draft", json=body).status_code == 204
    seen = world.login("deputy1@example.org").get(f"{SCHOOL}/assignments/{given['id']}")
    assert names(seen.json()["people"]) == {"teacher1": "STARTED"}
    assert SECRET not in seen.text


def run(world: World) -> dict[str, str]:
    """Runs the schedule and returns the address and text of each email."""
    world.session.rollback()
    notifications.run_scheduled(world.session)
    return sent(world)


def sent(world: World) -> dict[str, str]:
    world.inbox.clear()
    if world.queued:
        world.deliver()
    return {m["To"].split("@")[0]: body(m) for m in world.inbox}


def body(message: EmailMessage) -> str:
    return str(message.get_content())


def move_time(world: World, assignment: Json, **delta: float) -> None:
    """As if this much time had passed for the assignment and its notices."""
    shift = {"shift": timedelta(**delta), "id": assignment["id"]}
    world.session.execute(
        text(
            "UPDATE survey_assignments SET opens_at = opens_at - :shift, due_at = due_at - :shift"
            " WHERE id = :id"
        ),
        shift,
    )
    world.session.execute(
        text("UPDATE notifications SET created_at = created_at - :shift WHERE assignment_id = :id"),
        shift,
    )
    world.session.commit()


def test_schedule_tells_once_and_reminds_twice(world: World) -> None:
    admin, _ = world.admin(), two_schools(world)
    item = question()
    due = (now() + timedelta(days=10)).isoformat()
    given = assign(admin, publish(admin, content(item)), roles=["TEACHER"], due_at=due)

    first = run(world)
    assert first.keys() == {"teacher1", "teacher2"}
    assert f"/ru/assignments/{given['id']}" in first["teacher1"]
    assert "«Опрос ru»" in first["teacher1"]
    assert run(world) == {}
    move_time(world, given, days=6)  # four days left
    assert run(world) == {}
    answer(world, "teacher2", given, item)
    move_time(world, given, days=1.5)  # two and a half
    assert run(world).keys() == {"teacher1"}
    assert run(world) == {}
    move_time(world, given, days=2)  # half a day
    assert run(world).keys() == {"teacher1"}
    assert run(world) == {}
    move_time(world, given, days=1)  # too late
    assert run(world) == {}


def test_no_reminder_right_after_a_short_notice_assignment(world: World) -> None:
    admin, _ = world.admin(), two_schools(world)
    due = (now() + timedelta(days=2)).isoformat()
    given = assign(admin, publish(admin), roles=["TEACHER"], due_at=due)
    assert len(run(world)) == 2
    assert run(world) == {}
    move_time(world, given, days=1.5)
    assert len(run(world)) == 2


def test_nothing_is_sent_for_surveys_that_cannot_be_answered(world: World) -> None:
    admin, _ = world.admin(), two_schools(world)
    id_ = publish(admin)
    paused = assign(admin, id_, roles=["TEACHER"])
    admin.put(f"{ADMIN}/{paused['id']}", json={"status": "PAUSED", "due_at": None})
    assign(admin, id_, roles=["TEACHER"], opens_at="2090-01-01T00:00:00Z")
    assert run(world) == {}

    # Answered, or closed, while the email was still waiting to go out.
    item = question()
    given = assign(admin, publish(admin, content(item), code="second"), roles=["TEACHER"])
    world.session.rollback()
    notifications.run_scheduled(world.session)
    answer(world, "teacher1", given, item)
    assert sent(world).keys() == {"teacher2"}


def test_leader_reminds_only_their_people_once_a_day(world: World) -> None:
    admin, (one, two) = world.admin(), two_schools(world)
    item = question()
    given = assign(admin, publish(admin, content(item)), school_ids=[str(one.id), str(two.id)])
    person(world, "extra1", Role.TEACHER, one)
    path = f"/assignments/{given['id']}/remind"

    def remind(client: TestClient, url: str) -> int:
        response = client.post(url)
        assert response.status_code == 200, response.text
        return int(response.json()["reminded"])

    deputy, director = (world.login(f"{n}1@example.org") for n in ("deputy", "director"))
    assert remind(deputy, SCHOOL + path) == 1
    assert sent(world).keys() == {"teacher1"}
    assert remind(deputy, SCHOOL + path) == 0
    assert remind(director, SCHOOL + path) == 3
    assert sent(world).keys() == {"director1", "deputy1", "organizer1"}
    assert remind(admin, ADMIN + path.removeprefix("/assignments")) == 3
    assert sent(world).keys() == {"director2", "deputy2", "teacher2"}
    events = [e for e in world.audit() if e.action == "assignment.reminded"]
    assert [(e.school_id, e.details) for e in events] == [
        (one.id, {"people": 1}),
        (one.id, {"people": 3}),
        (None, {"people": 3}),
    ]

    admin.put(f"{ADMIN}/{given['id']}", json={"status": "CLOSED", "due_at": None})
    assert director.post(SCHOOL + path).json()["code"] == "assignment_not_open"


def test_notifications_belong_to_one_person(world: World) -> None:
    admin, _ = world.admin(), two_schools(world)
    given = assign(admin, publish(admin), roles=["TEACHER"])
    run(world)
    mine, other = (world.login(f"teacher{n}@example.org") for n in (1, 2))
    path = f"{API}/notifications"
    [notice] = mine.get(path).json()
    assert (notice["assignment_id"], notice["type"]) == (given["id"], "SURVEY_ASSIGNED")
    assert (notice["is_read"], mine.get(f"{path}/unread").json()) == (False, 1)
    assert mine.post(f"{path}/read").status_code == 204
    assert mine.get(f"{path}/unread").json() == 0
    assert other.get(f"{path}/unread").json() == 1
    assert world.login("director1@example.org").get(path).json() == []
    assert world.client().get(path).status_code == 401


def test_reminders_do_not_mark_who_answered_anonymously(world: World) -> None:
    admin, _ = world.admin(), two_schools(world)
    item = question()
    id_ = publish(admin, content(item), anonymity_mode="ANONYMOUS")
    given = assign(admin, id_, roles=["TEACHER"])
    answer(world, "teacher1", given, item)
    before = world.session.scalars(text("SELECT xmin::text FROM assignment_recipients")).all()
    assert run(world).keys() == {"teacher2"}
    after = world.session.scalars(text("SELECT xmin::text FROM assignment_recipients")).all()
    assert before == after
    assert len(world.session.scalars(select(Notification.id)).all()) == 1


def test_the_schedule_runs_by_day() -> None:
    entry = celery_app.conf.beat_schedule["notify"]
    assert celery_app.conf.timezone == "Asia/Bishkek"
    assert entry["schedule"].hour == set(range(8, 21))
    celery_app.loader.import_default_modules()
    assert entry["task"] in celery_app.tasks


def test_overview_shows_what_needs_attention(world: World) -> None:
    admin, (one, _) = world.admin(), two_schools(world)
    person(world, "new", Role.TEACHER, world.school("s3"), UserStatus.PENDING_APPROVAL)
    person(world, "waiting", Role.TEACHER, one, UserStatus.PENDING_APPROVAL)
    item = question()
    teachers = assign(admin, publish(admin, content(item)), roles=["TEACHER"])
    other = question()
    directors = assign(
        admin, publish(admin, content(other), code="other"), roles=["SCHOOL_DIRECTOR"]
    )
    answer(world, "teacher2", teachers, item)
    answer(world, "director2", directors, other)
    answer(world, "director1", directors, other)

    found = admin.get(f"{API}/admin/overview")
    body = found.json()
    assert (body["waiting"], body["invited"]) == (2, 0)
    assert (body["active_schools"], body["staffed_schools"], body["staff"]) == (3, 2, 8)
    assert {s["id"]: (s["submitted"], s["recipients"]) for s in body["surveys"]} == {
        teachers["id"]: (1, 2),
        directors["id"]: (2, 2),
    }
    # The furthest behind first.
    assert [(s["school"]["name_ky"], s["submitted"], s["recipients"]) for s in body["schools"]] == [
        ("s1", 1, 2),
        ("s2", 2, 2),
    ]
    first = next(s for s in body["surveys"] if s["id"] == teachers["id"])
    assert (first["schools"], first["roles"]) == (2, ["TEACHER"])
    assert SECRET not in found.text

    later = publish(admin, content(question()), code="later")
    body = admin.get(f"{API}/admin/overview").json()
    assert [survey["survey_id"] for survey in body["ready"]] == [later]
    future = assign(admin, later, roles=["TEACHER"], opens_at="2099-01-01T00:00:00Z")
    body = admin.get(f"{API}/admin/overview").json()
    assert [survey["id"] for survey in body["planned"]] == [future["id"]]
    assert (len(body["surveys"]), body["ready"]) == (2, [])

    world.session.execute(text("UPDATE survey_assignments SET status = 'CLOSED'"))
    world.session.commit()
    body = admin.get(f"{API}/admin/overview").json()
    assert (body["surveys"], body["planned"], body["schools"]) == ([], [], [])
