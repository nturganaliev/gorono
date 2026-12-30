"""Answering without an account. The link opens one survey and nothing else."""

import io
import logging
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.security import now
from app.models import AnonymousResponse, PublicResponse, SurveyAssignment
from app.models.enums import Role
from tests.test_assignments import ADMIN, publish
from tests.test_results import RESULTS, close, export, get, teachers
from tests.test_schedule import shift
from tests.test_surveys import SURVEYS, Json, content, question
from tests.world import API, World

pytestmark = pytest.mark.integration
PUBLIC = f"{API}/public/surveys"


def link(admin: TestClient, survey_id: str, **extra: Any) -> Json:
    body = {"survey_id": survey_id, "due_at": "2095-01-01T00:00:00Z"} | extra
    response = admin.post(f"{ADMIN}/public", json=body)
    assert response.status_code == 201, response.text
    found: Json = response.json()
    return found


def path_of(given: Json) -> str:
    return f"{PUBLIC}/{given['public_url'].rsplit('/', 1)[1]}"


def send(
    client: TestClient, given: Json, answers: Json, name: str | None = None, **more: Any
) -> str:
    body = {"visit": str(uuid4()), "answers": answers, "full_name": name} | more
    response = client.post(f"{path_of(given)}/submit", json=body)
    return "ok" if response.status_code == 204 else str(response.json()["code"])


def look(client: TestClient, given: Json, visit: UUID | None = None) -> Any:
    return client.get(path_of(given), params={"visit": str(visit or uuid4())})


def test_anonymous_answers_leave_nothing_but_the_answers(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    admin, visitor = world.admin(answers=True), world.client()
    item = question("SINGLE_CHOICE", 2)
    id_ = publish(admin, content(item), anonymity_mode="ANONYMOUS")
    given = link(admin, id_)
    assert (given["channel"], given["recipients"], given["submitted"]) == ("PUBLIC", 0, 0)
    assert len(given["public_url"].rsplit("/", 1)[1]) == 32

    caplog.set_level(logging.INFO)
    caplog.clear()
    found = look(visitor, given).json()
    assert (found["anonymity_mode"], found["once"]) == ("ANONYMOUS", True)
    assert "marking" not in found
    chosen = {item["id"]: item["options"][0]["id"]}
    for _ in range(4):
        # A name that was sent all the same is not kept.
        assert send(visitor, given, chosen, "Иванова Анна") == "ok"
    assert not [r for r in caplog.records if r.name == "app.access"]

    columns = {c.name for c in AnonymousResponse.__table__.columns}
    assert columns == {"id", "assignment_id", "answers"}
    assert world.session.scalars(select(PublicResponse)).all() == []
    assert not [e for e in world.audit() if "Анна" in str(e.details)]

    assert get(admin, given)["hidden"] == "NOT_CLOSED"
    close(admin, given)
    assert get(admin, given)["hidden"] == "TOO_FEW"
    enough = link(admin, id_)
    for _ in range(5):
        assert send(visitor, enough, chosen) == "ok"
    close(admin, enough)
    results = get(admin, enough)
    assert (results["submitted"], results["responses"], results["recipients"]) == (5, 5, 0)
    assert (results["hidden"], results["detailed"], results["overdue"]) == (None, False, 0)
    assert admin.get(f"{RESULTS}/{enough['id']}/answers").status_code == 403


def test_named_answers_need_a_full_name_and_reach_the_results(world: World) -> None:
    admin, plain = world.admin(answers=True), world.admin("plain@example.org")
    visitor = world.client()
    item = question("SINGLE_CHOICE", 3)
    survey = publish(admin, content(item) | {"shuffle_options": True})
    given = link(admin, survey)
    answers = {item["id"]: item["options"][1]["id"]}
    assert send(visitor, given, answers) == "name_required"
    for wrong in ("", "Анна", "Анна 5", "Анна https://spam.example", "== Анна"):
        assert send(visitor, given, answers, wrong) == "validation_error", wrong
    assert send(visitor, given, {}, "Иванова Анна") == "answers_invalid"

    visit = uuid4()
    shown = look(visitor, given, visit).json()["content"]
    assert look(visitor, given, visit).json()["content"] == shown  # after a refresh
    assert send(visitor, given, answers, "  Ибраимова   Айгүл-Нур А. ", visit=str(visit)) == "ok"
    # The reply got lost and the browser sends it again.
    assert send(visitor, given, answers, "Ибраимова Айгүл-Нур А.", visit=str(visit)) == "ok"

    [stored] = world.session.scalars(select(PublicResponse)).all()
    assert stored.full_name == "Ибраимова Айгүл-Нур А."
    order = [o["id"] for o in shown["sections"][0]["questions"][0]["options"]]
    assert stored.option_order == {item["id"]: order}

    [listed] = [r for r in admin.get(RESULTS).json() if r["id"] == given["id"]]
    assert (listed["channel"], listed["submitted"]) == ("PUBLIC", 1)
    [row] = admin.get(f"{RESULTS}/{given['id']}/answers").json()["items"]
    assert (row["last_name"], row["role"], row["school"]) == (stored.full_name, None, None)
    one = admin.get(f"{RESULTS}/{given['id']}/answers/{row['id']}").json()
    assert one["answers"] == answers
    assert one["content"] == shown
    book = load_workbook(io.BytesIO(export(admin, given, "answers", "xlsx").content))
    cells = [cell.value or "" for cell in book.worksheets[0][2]]
    assert cells[:3] == [stored.full_name, "", "Публичная ссылка"]
    # There is no school to narrow by.
    school = {"school_id": str(world.school().id)}
    assert given["id"] not in admin.get(RESULTS, params=school).text
    assert admin.get(f"{RESULTS}/{given['id']}/answers", params=school).status_code == 404
    assert export(admin, given, "answers", "csv", **school).status_code == 404

    # Without the separate permission: nothing until it is closed, and never a name.
    assert get(plain, given)["hidden"] == "NOT_CLOSED"
    assert plain.get(f"{RESULTS}/{given['id']}/answers").status_code == 403
    close(admin, given)
    assert get(plain, given)["hidden"] == "TOO_FEW"


def test_the_link_follows_the_schedule_and_can_be_switched_off(world: World) -> None:
    admin, visitor = world.admin(), world.client()
    item = question()
    given = link(admin, publish(admin, content(item), anonymity_mode="ANONYMOUS"))
    answers = {item["id"]: "да"}

    def state() -> tuple[str, str]:
        found = look(visitor, given)
        return "ok" if found.is_success else found.json()["code"], send(visitor, given, answers)

    shift(world, given, opens=10, due=60)
    assert state() == ("assignment_not_started", "assignment_not_started")
    assert item["id"] not in look(visitor, given).text
    shift(world, given, opens=-10, due=60)
    assert state() == ("ok", "ok")
    shift(world, given, opens=-60, due=-4)  # the page was open when the time ran out
    assert state() == ("assignment_ended", "ok")
    shift(world, given, opens=-60, due=-6)
    assert state() == ("assignment_ended", "assignment_ended")

    later = (now() + timedelta(hours=1)).isoformat()
    path = f"{ADMIN}/{given['id']}"
    assert admin.put(path, json={"status": "PAUSED", "due_at": later}).is_success
    assert state() == ("assignment_paused", "assignment_paused")
    assert admin.put(path, json={"status": "ACTIVE"}).is_success
    assert state() == ("ok", "ok")
    assert admin.put(path, json={"status": "CLOSED"}).is_success
    assert state() == ("assignment_ended", "assignment_ended")
    given["public_url"] = "https://x/s/" + "a" * 32
    assert state() == ("link_not_found", "link_not_found")


def test_a_link_takes_only_so_many_answers(world: World) -> None:
    admin, visitor = world.admin(), world.client()
    item = question()
    given = link(admin, publish(admin, content(item)), response_limit=2, once=False)
    answers = {item["id"]: "да"}
    assert look(visitor, given).json()["once"] is False
    results = [send(visitor, given, answers, "Иванова Анна") for _ in range(3)]
    assert results == ["ok", "ok", "link_full"]
    assert look(visitor, given).json()["code"] == "link_full"
    path = f"{ADMIN}/{given['id']}"
    assert admin.put(path, json={"status": "ACTIVE"}).json()["response_limit"] == 2
    changed = {"status": "ACTIVE", "response_limit": None}
    assert admin.put(path, json=changed).json()["response_limit"] is None
    assert send(visitor, given, answers, "Иванова Анна") == "ok"


def test_one_address_cannot_send_without_end(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.api.v1.public.ANSWERS", 5)
    admin, visitor = world.admin(), world.client()
    item = question()
    given = link(admin, publish(admin, content(item), anonymity_mode="ANONYMOUS"))
    results = [send(visitor, given, {item["id"]: "да"}) for _ in range(7)]
    assert results == ["ok"] * 5 + ["rate_limited"] * 2


def test_only_administrators_make_links_and_never_for_tests(world: World) -> None:
    admin, visitor = world.admin(), world.client()
    world.user("d@example.org", Role.SCHOOL_DIRECTOR, world.school())
    body = {"survey_id": publish(admin), "due_at": "2095-01-01T00:00:00Z"}
    assert world.login("d@example.org").post(f"{ADMIN}/public", json=body).status_code == 403
    assert visitor.post(f"{ADMIN}/public", json=body).status_code == 401
    wrong = body | {"due_at": "2020-01-01T00:00:00Z"}
    assert admin.post(f"{ADMIN}/public", json=wrong).json()["code"] == "due_date_invalid"
    assert admin.post(f"{ADMIN}/public", json=body | {"response_limit": 0}).status_code == 422
    world.session.execute(text("UPDATE surveys SET assessment_type = 'TEST'"))
    world.session.commit()
    assert admin.post(f"{ADMIN}/public", json=body).json()["code"] == "test_not_public"


def test_links_stay_out_of_what_schools_see(world: World) -> None:
    admin, school, visitor = world.admin(), world.school(), world.client()
    teachers(world, school, "t1")
    world.user("d@example.org", Role.SCHOOL_DIRECTOR, school)
    item = question()
    survey = publish(admin, content(item))
    given = link(admin, survey)
    assert admin.post(f"{SURVEYS}/{survey}/unpublish").is_success  # nobody has answered
    assert look(visitor, given).json()["code"] == "link_not_found"

    survey = publish(admin, content(item), code="second")
    given = link(admin, survey)
    assert send(visitor, given, {item["id"]: "да"}, "Иванова Анна") == "ok"
    assert admin.post(f"{SURVEYS}/{survey}/unpublish").json()["code"] == "survey_has_answers"
    [current] = admin.get(f"{API}/admin/overview").json()["surveys"]
    assert (current["channel"], current["submitted"], current["recipients"]) == ("PUBLIC", 1, 0)
    assert current["can_remind"] is False
    for client in (world.login("t1@example.org"), world.login("d@example.org")):
        assert client.get(f"{API}/assignments").json() == []
        assert client.get(f"{RESULTS}/{given['id']}").status_code == 403
        assert client.get(f"{API}/assignments/{given['id']}").status_code == 404
    assert "Иванова" not in world.login("d@example.org").get(f"{API}/school/assignments").text


def test_the_database_refuses_a_name_for_an_anonymous_survey(world: World) -> None:
    admin = world.admin()
    given = link(admin, publish(admin, anonymity_mode="ANONYMOUS"))
    world.session.add(
        PublicResponse(assignment_id=UUID(given["id"]), full_name="Иванова Анна", answers={})
    )
    with pytest.raises(DBAPIError, match="does not accept"):
        world.session.flush()
    world.session.rollback()
    assignment = world.session.get_one(SurveyAssignment, UUID(given["id"]))
    assignment.public_code = None
    with pytest.raises(DBAPIError, match="public_has_code"):
        world.session.flush()
    world.session.rollback()
