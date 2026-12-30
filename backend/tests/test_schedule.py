"""When a survey can be answered. The server decides; the pages only say so."""

from datetime import timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.core.security import now
from app.models import SurveyAssignment
from tests.test_assignments import ADMIN, MINE, assign, publish
from tests.test_results import RESULTS, submit, teachers
from tests.test_surveys import Json, content, question
from tests.world import World

pytestmark = pytest.mark.integration


def shift(world: World, given: Json, *, opens: float, due: float) -> None:
    """The start and the end, in minutes from now."""
    values = {
        "opens_at": now() + timedelta(minutes=opens),
        "due_at": now() + timedelta(minutes=due),
    }
    query = update(SurveyAssignment).where(SurveyAssignment.id == UUID(given["id"]))
    world.session.execute(query.values(**values))
    world.session.commit()


def code(client: TestClient, method: str, path: str, body: Json | None = None) -> str:
    response = client.request(method, path, json=body)
    return "ok" if response.is_success else str(response.json()["code"])


@pytest.mark.parametrize("mode", ["IDENTIFIED", "ANONYMOUS"])
def test_a_survey_opens_and_closes_by_itself(world: World, mode: str) -> None:
    admin = world.admin()
    teachers(world, world.school(), "t1", "t2")
    item = question()
    given = assign(admin, publish(admin, content(item), anonymity_mode=mode), roles=["TEACHER"])
    person, path = world.login("t1@example.org"), f"{MINE}/{given['id']}"
    body = {"attempt": 1, "answers": {item["id"]: "да"}}

    shift(world, given, opens=10, due=60)
    assert person.get(MINE).json() == []
    refused = person.get(path)
    assert (refused.status_code, refused.json()["code"]) == (409, "assignment_not_started")
    assert list(refused.json()["details"]) == ["opens_at"]
    assert item["id"] not in refused.text
    assert code(person, "PUT", f"{path}/draft", body) == "assignment_not_started"
    assert code(person, "POST", f"{path}/submit", body) == "assignment_not_started"
    [row] = admin.get(ADMIN, params={"survey_id": survey_of(world, given)}).json()
    assert (row["started"], row["ended"]) == (False, False)

    shift(world, given, opens=-1, due=60)
    found = person.get(path).json()
    assert found["can_answer"] is True
    assert 3500 < found["seconds_left"] <= 3600
    assert found["grace_seconds"] == 300

    # The page was open when the time ran out.
    shift(world, given, opens=-60, due=-4)
    assert person.get(path).json()["can_answer"] is False
    assert person.get(path).json()["seconds_left"] < 0
    assert code(person, "POST", f"{path}/submit", body) == "ok"

    shift(world, given, opens=-60, due=-5.01)
    late = world.login("t2@example.org")
    assert code(late, "POST", f"{path}/submit", body) == "assignment_ended"
    assert late.get(MINE).json()[0]["can_answer"] is False


def survey_of(world: World, given: Json) -> str:
    assignment = world.session.get_one(SurveyAssignment, UUID(given["id"]))
    return str(assignment.version.survey_id)


def test_a_started_answer_is_not_lost_when_the_time_runs_out(world: World) -> None:
    admin = world.admin(answers=True)
    teachers(world, world.school(), "t1")
    item = question()
    given = assign(admin, publish(admin, content(item)), roles=["TEACHER"])
    person, path = world.login("t1@example.org"), f"{MINE}/{given['id']}"
    body: Json = {"attempt": 1, "answers": {item["id"]: "половина"}}
    assert code(person, "PUT", f"{path}/draft", body) == "ok"

    # Even after a refresh, whoever has started may finish.
    shift(world, given, opens=-60, due=-4)
    assert person.get(path).json()["can_answer"] is True
    assert code(person, "PUT", f"{path}/draft", body) == "ok"

    shift(world, given, opens=-60, due=-6)
    found = person.get(path).json()
    assert (found["can_answer"], found["draft"]) == (False, body["answers"])
    assert code(person, "PUT", f"{path}/draft", body) == "assignment_ended"
    assert code(person, "POST", f"{path}/submit", body) == "assignment_ended"
    results = admin.get(f"{RESULTS}/{given['id']}")
    assert (results.json()["submitted"], results.json()["responses"]) == (0, 0)
    assert "половина" not in results.text

    # If Gorono gives more time, the draft goes on from where it was.
    later = {"status": "ACTIVE", "due_at": (now() + timedelta(hours=1)).isoformat()}
    assert code(admin, "PUT", f"{ADMIN}/{given['id']}", later) == "ok"
    assert person.get(path).json()["can_answer"] is True
    submit(world, "t1", given, body["answers"])


def test_closing_or_pausing_by_hand_gives_no_extra_time(world: World) -> None:
    admin = world.admin()
    teachers(world, world.school(), "t1")
    item = question()
    given = assign(admin, publish(admin, content(item)), roles=["TEACHER"])
    person, path = world.login("t1@example.org"), f"{MINE}/{given['id']}"
    body = {"attempt": 1, "answers": {item["id"]: "да"}}
    assert code(person, "PUT", f"{path}/draft", body) == "ok"
    for status, expected in (("PAUSED", "assignment_paused"), ("CLOSED", "assignment_ended")):
        assert code(admin, "PUT", f"{ADMIN}/{given['id']}", {"status": status}) == "ok"
        assert person.get(path).json()["can_answer"] is False
        assert code(person, "POST", f"{path}/submit", body) == expected


def test_the_start_moves_until_the_survey_has_begun(world: World) -> None:
    admin = world.admin()
    teachers(world, world.school(), "t1")
    given = assign(
        admin,
        publish(admin),
        roles=["TEACHER"],
        opens_at="2090-01-01T09:30:00+06:00",
        due_at="2090-01-01T11:00:00+06:00",
    )
    path = f"{ADMIN}/{given['id']}"
    assert (given["opens_at"], given["due_at"]) == ("2090-01-01T03:30:00Z", "2090-01-01T05:00:00Z")

    def change(**dates: str | None) -> str:
        return code(admin, "PUT", path, {"status": "ACTIVE"} | dates)

    assert change(opens_at="2090-01-01T11:00:00+06:00") == "due_date_invalid"
    assert change(due_at="2090-01-01T09:30:00+06:00") == "due_date_invalid"
    assert change(opens_at="2090-01-02T09:00:00") == "validation_error"  # no time zone
    assert change(opens_at="2090-01-02T09:00:00Z", due_at="2090-01-02T10:00:00Z") == "ok"
    assert change() == "ok"  # nothing given, nothing changed
    changed = admin.put(path, json={"status": "ACTIVE"}).json()
    assert changed["opens_at"] == "2090-01-02T09:00:00Z"
    assert change(opens_at=now().isoformat()) == "ok"
    assert change(opens_at="2090-01-01T00:00:00Z") == "assignment_started"
    assert change(due_at="2090-01-03T00:00:00Z") == "ok"
    fields = [e.details["fields"] for e in world.audit() if e.action == "assignment.updated"]
    assert fields == [["opens_at", "due_at"], ["opens_at"], ["due_at"]]
    teacher = world.login("t1@example.org")
    assert code(teacher, "PUT", path, {"status": "CLOSED"}) == "forbidden"


def test_a_stranger_does_not_learn_that_a_survey_is_planned(world: World) -> None:
    admin, school = world.admin(), world.school()
    teachers(world, school, "t1", "t2")
    first = world.login("t1@example.org").get("/api/v1/auth/me").json()["id"]
    given = assign(admin, publish(admin), user_ids=[first], opens_at="2090-01-01T00:00:00Z")
    stranger = world.login("t2@example.org")
    assert code(stranger, "GET", f"{MINE}/{given['id']}") == "not_found"
