from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.security import now
from app.models import AnonymousResponse, AssignmentRecipient, SurveyResponse, User
from app.models.enums import Role, UserStatus
from app.schemas.assignment import AnswersInput
from app.schemas.survey import SurveyContent
from app.services import notifications
from app.services.responses import check
from tests.test_surveys import SURVEYS, Json, content, question, survey
from tests.world import API, World

pytestmark = pytest.mark.integration
ADMIN = f"{API}/admin/assignments"
MINE = f"{API}/assignments"
END = "2090-01-01T00:00:00Z"


def publish(admin: TestClient, body: Json | None = None, **extra: Any) -> str:
    created = admin.post(SURVEYS, json=survey(body, **extra)).json()
    assert admin.post(f"{SURVEYS}/{created['id']}/publish", json={"revision": 1}).is_success
    return str(created["id"])


def assign(admin: TestClient, survey_id: str, **extra: Any) -> Json:
    dates = {"due_at": "2095-01-01T00:00:00Z"}
    response = admin.post(ADMIN, json={"survey_id": survey_id} | dates | extra)
    assert response.status_code == 201, response.text
    result: Json = response.json()
    return result


def recipients(world: World, assignment: Json) -> set[str]:
    world.session.rollback()
    query = select(User.email).join(AssignmentRecipient, AssignmentRecipient.user_id == User.id)
    return {
        email.split("@")[0]
        for email in world.session.scalars(
            query.where(AssignmentRecipient.assignment_id == assignment["id"])
        )
    }


def test_schools_and_roles_combine_and_people_are_added_once(world: World) -> None:
    admin, one, two = world.admin(), world.school("s1"), world.school("s2")
    t1 = world.user("t1@example.org", Role.TEACHER, one)
    world.user("d1@example.org", Role.SCHOOL_DIRECTOR, one)
    world.user("t2@example.org", Role.TEACHER, two)
    centre = world.user("centre@example.org", Role.DEVELOPMENT_SPECIALIST)
    world.user("off@example.org", Role.TEACHER, one, UserStatus.SUSPENDED)
    world.user("wait@example.org", Role.TEACHER, one, UserStatus.PENDING_APPROVAL)
    id_ = publish(admin)

    cases: list[tuple[Json, set[str]]] = [
        ({"school_ids": [str(one.id)]}, {"t1", "d1"}),
        ({"roles": ["TEACHER"]}, {"t1", "t2"}),
        ({"school_ids": [str(one.id)], "roles": ["TEACHER"]}, {"t1"}),
        ({"user_ids": [str(centre.id)]}, {"centre"}),
        (
            {"roles": ["TEACHER"], "user_ids": [str(t1.id), str(centre.id)]},
            {"t1", "t2", "centre"},
        ),
    ]
    for audience, expected in cases:
        size = admin.post(f"{ADMIN}/audience", json={"survey_id": id_} | audience).json()
        created = assign(admin, id_, **audience)
        assert recipients(world, created) == expected
        assert created["recipients"] == size["recipients"] == len(expected)
    assert len(admin.get(ADMIN, params={"survey_id": id_}).json()) == 5


def test_bad_assignments_are_refused(world: World) -> None:
    admin, school = world.admin(), world.school()
    pending = world.user("p@example.org", Role.TEACHER, school, UserStatus.PENDING_APPROVAL)
    boss = world.session.scalars(select(User).where(User.email == "admin@example.org")).one()
    id_ = publish(admin)
    draft = admin.post(SURVEYS, json=survey(code="draft")).json()["id"]
    past = (now() - timedelta(days=1)).isoformat()
    due = {"due_at": "2095-01-01T00:00:00Z"}
    teachers = {"survey_id": id_, "roles": ["TEACHER"]} | due
    for body, code in (
        ({"survey_id": id_}, "validation_error"),
        ({"survey_id": id_, "roles": ["GORONO_ADMIN"]}, "validation_error"),
        (teachers | {"max_attempts": 0}, "validation_error"),
        ({"survey_id": id_, "roles": ["TEACHER"]}, "validation_error"),  # no end date
        (teachers | {"due_at": "2030-01-01T00:00:00"}, "validation_error"),
        (teachers | {"due_at": past}, "due_date_invalid"),
        (teachers | {"survey_id": draft}, "survey_not_published"),
        (teachers | {"survey_id": str(uuid4())}, "not_found"),
        (due | {"survey_id": id_, "school_ids": [str(uuid4())]}, "audience_unavailable"),
        (due | {"survey_id": id_, "user_ids": [str(pending.id)]}, "audience_unavailable"),
        (due | {"survey_id": id_, "user_ids": [str(boss.id)]}, "audience_unavailable"),
    ):
        assert admin.post(ADMIN, json=body).json()["code"] == code, body


def test_people_approved_or_moved_later_join_open_assignments(world: World) -> None:
    admin, one, two = world.admin(), world.school("s1"), world.school("s2")
    user = world.user("late@example.org", Role.TEACHER, one, UserStatus.PENDING_APPROVAL)
    id_ = publish(admin)
    first = assign(admin, id_, school_ids=[str(one.id)])
    closed = assign(admin, id_, school_ids=[str(one.id)])
    admin.put(f"{ADMIN}/{closed['id']}", json={"status": "CLOSED", "due_at": None})
    second = assign(admin, id_, school_ids=[str(two.id)], roles=["SCHOOL_DEPUTY"])
    path = f"{API}/admin/users/{user.id}"

    assert admin.post(f"{path}/approve").is_success
    assert recipients(world, first) == {"late"}
    assert recipients(world, closed) == recipients(world, second) == set()
    assert admin.put(
        f"{path}/membership", json={"role": "SCHOOL_DEPUTY", "school_id": str(two.id)}
    ).is_success
    assert recipients(world, second) == {"late"}


def test_permanent_survey_is_answered_once(world: World) -> None:
    admin, school = world.admin(), world.school()
    world.user("t@example.org", Role.TEACHER, school)
    item = question()
    id_ = publish(admin, content(item), kind="PERMANENT")
    limits: list[Json] = [
        {"max_attempts": 2},
        {"max_attempts": None},
    ]
    for extra in limits:
        body: Json = {"survey_id": id_, "roles": ["TEACHER"], "due_at": END} | extra
        assert admin.post(ADMIN, json=body).json()["code"] == "permanent_once"

    unanswered = assign(admin, id_, roles=["TEACHER"], due_at=END)
    later = {"status": "ACTIVE", "due_at": "2091-01-01T00:00:00Z"}
    moved = admin.put(f"{ADMIN}/{unanswered['id']}", json=later).json()
    assert moved["due_at"] == "2091-01-01T00:00:00Z"
    assert assign(admin, id_, roles=["TEACHER"])["recipients"] == 0
    admin.put(f"{ADMIN}/{unanswered['id']}", json={"status": "CLOSED", "due_at": None})
    given = assign(admin, id_, roles=["TEACHER"])
    assert given["recipients"] == 1
    body = {"attempt": 1, "answers": {item["id"]: "да"}}
    teacher = world.login("t@example.org")
    assert teacher.post(f"{MINE}/{given['id']}/submit", json=body).status_code == 204
    admin.put(f"{ADMIN}/{given['id']}", json={"status": "CLOSED", "due_at": None})
    assert assign(admin, id_, roles=["TEACHER"])["recipients"] == 0


def test_answering_with_a_draft_and_unlimited_attempts(world: World) -> None:
    admin = world.admin()
    world.user("c@example.org", Role.DEVELOPMENT_SPECIALIST)
    name, choice = question(), question("SINGLE_CHOICE", 2)
    given = assign(
        admin,
        publish(admin, content(name, choice)),
        roles=["DEVELOPMENT_SPECIALIST"],
        max_attempts=None,
    )
    person, path = world.login("c@example.org"), f"{MINE}/{given['id']}"
    option = choice["options"][0]["id"]

    draft = {"attempt": 1, "answers": {name["id"]: "Нач"}}
    assert person.put(f"{path}/draft", json=draft).status_code == 204
    assert person.get(MINE).json()[0]["progress"] == "STARTED"
    assert person.get(path).json()["draft"] == {name["id"]: "Нач"}
    incomplete = person.post(f"{path}/submit", json=draft)
    assert incomplete.json()["details"] == [{"question_id": choice["id"], "code": "required"}]
    assert person.get(f"{path}/responses/1").status_code == 404

    for attempt in (1, 2):
        body = {"attempt": attempt, "answers": {name["id"]: f"№{attempt}", choice["id"]: option}}
        assert person.post(f"{path}/submit", json=body).status_code == 204
        # The same request again, for example after a lost connection.
        assert person.post(f"{path}/submit", json=body).json()["code"] == "attempt_conflict"
        assert person.put(f"{path}/draft", json=body).json()["code"] == "attempt_conflict"
    detail = person.get(path).json()
    assert (detail["progress"], detail["can_answer"], detail["draft"]) == ("SUBMITTED", True, {})
    assert [r["attempt_number"] for r in detail["responses"]] == [1, 2]
    assert person.get(f"{path}/responses/1").json()["answers"][name["id"]] == "№1"
    listed = admin.get(ADMIN, params={"survey_id": publish_id(world, given)}).json()
    assert listed[0]["submitted"] == 1


def publish_id(world: World, assignment: Json) -> str:
    query = text(
        "SELECT v.survey_id FROM survey_versions v JOIN survey_assignments a"
        " ON a.survey_version_id = v.id WHERE a.id = :id"
    )
    world.session.rollback()
    return str(world.session.scalar(query, {"id": assignment["id"]}))


def test_attempt_limit_and_closing(world: World) -> None:
    admin, school = world.admin(), world.school()
    world.user("t@example.org", Role.TEACHER, school)
    item = question()
    id_ = publish(admin, content(item))
    given = assign(admin, id_, roles=["TEACHER"], max_attempts=1)
    teacher, path = world.login("t@example.org"), f"{MINE}/{given['id']}"

    def submit(attempt: int, target: str = path) -> str:
        body = {"attempt": attempt, "answers": {item["id"]: "да"}}
        response = teacher.post(f"{target}/submit", json=body)
        return "ok" if response.is_success else str(response.json()["code"])

    def change(assignment: Json, status: str, due_at: str | None = None) -> str:
        body = {"status": status, "due_at": due_at}
        response = admin.put(f"{ADMIN}/{assignment['id']}", json=body)
        return "ok" if response.is_success else str(response.json()["code"])

    change(given, "PAUSED")
    assert submit(1) == "assignment_paused"
    change(given, "ACTIVE")
    assert submit(1) == "ok"
    assert submit(2) == "attempts_exhausted"
    assert change(given, "ACTIVE", "2020-01-01T00:00:00Z") == "due_date_invalid"
    assert change(given, "CLOSED") == "ok"
    assert change(given, "ACTIVE") == "assignment_closed"
    assert teacher.get(f"{path}/responses/1").status_code == 200  # own history stays

    future = assign(admin, id_, roles=["TEACHER"], opens_at="2090-01-01T00:00:00Z")
    assert len(teacher.get(MINE).json()) == 1
    assert submit(1, f"{MINE}/{future['id']}") == "assignment_not_started"
    late = assign(admin, id_, roles=["TEACHER"])
    world.session.execute(
        text(
            "UPDATE survey_assignments SET opens_at = now() - interval '2 day',"
            " due_at = now() - interval '1 day' WHERE id = :id"
        ),
        {"id": late["id"]},
    )
    world.session.commit()
    assert submit(1, f"{MINE}/{late['id']}") == "assignment_ended"


@pytest.mark.parametrize("mode", ["ANONYMOUS", "IDENTIFIED"])
def test_simultaneous_submissions_use_one_attempt(world: World, mode: str) -> None:
    admin, school = world.admin(), world.school()
    world.user("t@example.org", Role.TEACHER, school)
    item = question()
    given = assign(admin, publish(admin, content(item), anonymity_mode=mode), roles=["TEACHER"])
    teacher = world.login("t@example.org")
    body = {"attempt": 1, "answers": {item["id"]: "да"}}

    def submit(_: int) -> int:
        return teacher.post(f"{MINE}/{given['id']}/submit", json=body).status_code

    with ThreadPoolExecutor(6) as pool:
        assert sorted(pool.map(submit, range(6))) == [204] + [409] * 5
    table = AnonymousResponse if mode == "ANONYMOUS" else SurveyResponse
    assert len(world.session.scalars(select(table.id)).all()) == 1


def test_nobody_reaches_someone_elses_survey(world: World) -> None:
    admin, school = world.admin(), world.school()
    owner = world.user("owner@example.org", Role.TEACHER, school)
    for name, role in (
        ("teacher", Role.TEACHER),
        ("deputy", Role.SCHOOL_DEPUTY),
        ("director", Role.SCHOOL_DIRECTOR),
    ):
        world.user(f"{name}@example.org", role, school)
    world.user("wait@example.org", Role.TEACHER, school, UserStatus.PENDING_APPROVAL)
    item = question()
    given = assign(admin, publish(admin, content(item)), user_ids=[str(owner.id)])
    path = f"{MINE}/{given['id']}"
    body = {"attempt": 1, "answers": {item["id"]: "секрет"}}
    assert world.login("owner@example.org").post(f"{path}/submit", json=body).is_success

    strangers = [world.login(f"{n}@example.org") for n in ("teacher", "deputy", "director")]
    for client, status in [
        *((c, 404) for c in (*strangers, admin)),
        (world.login("wait@example.org"), 403),
        (world.client(), 401),
    ]:
        for method, url in (
            ("GET", path),
            ("PUT", f"{path}/draft"),
            ("POST", f"{path}/submit"),
            ("GET", f"{path}/responses/1"),
        ):
            response = client.request(method, url, json=body)
            assert response.status_code == status, (method, url)
            assert "секрет" not in response.text
        listed = client.get(MINE)
        assert listed.status_code != 200 or listed.json() == []


def test_anonymous_answers_cannot_be_traced(world: World) -> None:
    admin, school = world.admin(), world.school()
    for n in range(3):
        world.user(f"t{n}@example.org", Role.TEACHER, school)
    item = question()
    id_ = publish(admin, content(item), anonymity_mode="ANONYMOUS")
    given = assign(admin, id_, roles=["TEACHER"])
    path, before = f"{MINE}/{given['id']}", len(world.audit())
    for n in (2, 0):
        teacher = world.login(f"t{n}@example.org")
        body = {"attempt": 1, "answers": {item["id"]: f"тайна {n}"}}
        assert teacher.put(f"{path}/draft", json=body).json()["code"] == "anonymous_draft"
        assert teacher.post(f"{path}/submit", json=body).status_code == 204
        assert teacher.post(f"{path}/submit", json=body).json()["code"] == "attempts_exhausted"
        detail = teacher.get(path)
        assert (detail.json()["progress"], detail.json()["responses"]) == ("SUBMITTED", [])
        assert "тайна" not in detail.text
        assert teacher.get(f"{path}/responses/1").status_code == 404

    assert len(world.audit()) == before
    assert set(AnonymousResponse.__table__.columns.keys()) == {"id", "assignment_id", "answers"}
    assert world.session.scalars(select(SurveyResponse)).all() == []
    # Not even PostgreSQL's own row stamps tell who submitted: all recipients share one.
    stamps = world.session.scalars(text("SELECT xmin::text FROM assignment_recipients")).all()
    assert (len(stamps), len(set(stamps))) == (3, 1)
    assert admin.get(ADMIN, params={"survey_id": id_}).json()[0]["submitted"] == 2


@pytest.mark.parametrize("mode", ["ANONYMOUS", "IDENTIFIED"])
def test_database_keeps_named_and_anonymous_answers_apart(world: World, mode: str) -> None:
    admin, school = world.admin(), world.school()
    user = world.user("t@example.org", Role.TEACHER, school)
    given = assign(admin, publish(admin, anonymity_mode=mode), roles=["TEACHER"])
    wrong = (
        SurveyResponse(assignment_id=given["id"], user_id=user.id, attempt_number=1, answers={})
        if mode == "ANONYMOUS"
        else AnonymousResponse(assignment_id=given["id"], answers={})
    )
    world.session.add(wrong)
    with pytest.raises(DBAPIError, match="does not accept"):
        world.session.flush()
    world.session.rollback()


def test_new_roles_register_with_and_without_a_school(world: World) -> None:
    school = world.school()
    for given, role, status in (
        (None, "DEVELOPMENT_SPECIALIST", 202),
        (school, "SCHOOL_ORGANIZER", 202),
        (school, "DEVELOPMENT_SPECIALIST", 422),
        (None, "SCHOOL_ORGANIZER", 422),
        (None, "GORONO_ADMIN", 422),
    ):
        response = world.register(given, f"{uuid4().hex}@example.org", role=role)
        assert response.status_code == status, role


def parsed(answers: Json) -> dict[UUID, str | list[UUID]]:
    """As the API receives them."""
    return AnswersInput.model_validate({"attempt": 1, "answers": answers}).answers


def test_answers_are_checked_against_the_questions() -> None:
    short, single, many = question(), question("SINGLE_CHOICE", 2), question("MULTIPLE_CHOICE", 3)
    optional = question("LONG_TEXT") | {"required": False}
    form = SurveyContent.model_validate(content(short, single, many, optional))
    a, b, _ = (o["id"] for o in many["options"])
    s, sid, mid = short["id"], single["id"], many["id"]
    good = {s: " да ", sid: single["options"][1]["id"], mid: [b, a]}

    def codes(answers: Json, *, complete: bool = True) -> list[str]:
        return [p.code for p in check(form, parsed(answers), complete=complete)[1]]

    clean, found = check(form, parsed(good), complete=True)
    assert (found, clean) == ([], {s: "да", sid: single["options"][1]["id"], mid: [a, b]})
    assert codes({}) == ["required"] * 3
    assert codes({}, complete=False) == []
    for bad in (
        {s: "x" * 1001},
        {s: "a\x00"},
        {s: [a]},
        {sid: a},
        {mid: [a, a]},
        {mid: [sid]},
        {mid: a},
        {str(uuid4()): "x"},
    ):
        assert codes(good | bad) == ["invalid"], bad


@pytest.mark.parametrize("mode", ["ANONYMOUS", "IDENTIFIED"])
def test_a_survey_nobody_answered_goes_back_to_a_draft(world: World, mode: str) -> None:
    admin, school = world.admin(), world.school()
    world.user("t@example.org", Role.TEACHER, school)
    item = question()
    id_ = publish(admin, content(item), anonymity_mode=mode)
    path = f"{SURVEYS}/{id_}"
    given = assign(admin, id_, roles=["TEACHER"])
    notifications.run_scheduled(world.session)
    teacher = world.login("t@example.org")
    assert len(teacher.get(MINE).json()) == len(teacher.get(f"{API}/notifications").json()) == 1
    assert teacher.post(f"{path}/unpublish").status_code == 403
    assert admin.get(SURVEYS).json()[0]["can_unpublish"] is True

    withdrawn = admin.post(f"{path}/unpublish")
    assert withdrawn.status_code == 200, withdrawn.text
    body = withdrawn.json()
    assert (body["status"], body["versions"], body["has_unpublished_changes"]) == (
        "DRAFT",
        [],
        True,
    )
    assert body["content"]["sections"][0]["questions"][0]["id"] == item["id"]
    assert teacher.get(MINE).json() == teacher.get(f"{API}/notifications").json() == []
    late = {"attempt": 1, "answers": {item["id"]: "да"}}
    assert teacher.post(f"{MINE}/{given['id']}/submit", json=late).status_code == 404
    event = world.audit()[-1]
    assert (event.action, event.details) == ("survey.unpublished", {"assignments": 1})
    assert admin.get(f"{API}/admin/audit-events").status_code == 200
    assert admin.post(f"{path}/unpublish").json()["code"] == "survey_not_published"

    # Published again it starts anew; one answer, and it stays for good.
    assert (
        admin.post(f"{path}/publish", json={"revision": 1}).json()["versions"][0]["version_number"]
        == 1
    )
    given = assign(admin, id_, roles=["TEACHER"])
    assert teacher.post(f"{MINE}/{given['id']}/submit", json=late).status_code == 204
    assert admin.get(SURVEYS).json()[0]["can_unpublish"] is False
    refused = admin.post(f"{path}/unpublish")
    assert (refused.status_code, refused.json()["code"]) == (409, "survey_has_answers")
    for statement in ("DELETE FROM survey_versions", "DELETE FROM survey_assignments"):
        world.session.rollback()
        with pytest.raises(DBAPIError, match="violates foreign key"):
            world.session.execute(text(statement))
    world.session.rollback()
    assert len(teacher.get(MINE).json()) == 1


def test_a_started_answer_keeps_the_survey_published(world: World) -> None:
    admin, school = world.admin(), world.school()
    world.user("t@example.org", Role.TEACHER, school)
    item = question()
    id_ = publish(admin, content(item))
    given = assign(admin, id_, roles=["TEACHER"])
    draft = {"attempt": 1, "answers": {item["id"]: "д"}}
    teacher = world.login("t@example.org")
    assert teacher.put(f"{MINE}/{given['id']}/draft", json=draft).status_code == 204
    assert admin.get(SURVEYS).json()[0]["can_unpublish"] is False
    assert admin.post(f"{SURVEYS}/{id_}/unpublish").json()["code"] == "survey_has_answers"


def test_an_unassigned_or_archived_survey_can_be_returned_and_deleted(world: World) -> None:
    admin = world.admin()
    path = f"{SURVEYS}/{publish(admin)}"
    admin.post(f"{path}/archive")
    assert admin.post(f"{path}/unpublish").json()["status"] == "DRAFT"
    assert admin.delete(path).status_code == 204
