from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.security import now
from app.models import Place, School
from app.models.enums import Role, UserStatus
from tests.test_assignments import ADMIN, assign, publish
from tests.test_progress import SECRET, answer, person, two_schools
from tests.test_results import RESULTS, close, submit, teachers
from tests.test_surveys import SURVEYS, Json, content, question, survey
from tests.world import API, World

pytestmark = pytest.mark.integration


def get(client: TestClient, page: str, **params: Any) -> Json:
    response = client.get(f"{API}/admin/{page}", params=params)
    assert response.status_code == 200, response.text
    assert SECRET not in response.text
    found: Json = response.json()
    return found


def district(world: World, name: str, *schools: School) -> tuple[Place, Place]:
    """A district with a village, where the schools stand."""
    oblast = world.session.query(Place).filter_by(parent_id=None).first()
    assert oblast
    # Places outlive a test, and two with one name cannot stand side by side.
    unique = f"{name} {uuid4().hex[:8]}"
    place = Place(name_ru=unique, name_ky=unique, parent_id=oblast.id)
    world.session.add(place)
    world.session.flush()
    village = Place(name_ru="Село", name_ky="Айыл", parent_id=place.id)
    world.session.add(village)
    world.session.flush()
    for school in schools:
        school.place_id = village.id
    world.session.commit()
    return place, village


def began(world: World, assignment: Json, days: int, due_in: int | None = None) -> None:
    due = now() + timedelta(days=due_in) if due_in is not None else None
    world.session.execute(
        text("UPDATE survey_assignments SET opens_at = :opens, due_at = :due WHERE id = :id"),
        {"opens": now() - timedelta(days=days), "due": due, "id": assignment["id"]},
    )
    world.session.commit()


def answered_on(world: World, name: str, moment: datetime) -> None:
    world.session.execute(
        text(
            "UPDATE responses SET submitted_at = :at"
            " WHERE user_id = (SELECT id FROM users WHERE email = :email)"
        ),
        {"at": moment, "email": f"{name}@example.org"},
    )
    world.session.commit()


def test_today_counts_days_and_looks_ahead(world: World) -> None:
    admin, school = world.admin(), world.school()
    names = [f"t{n}" for n in range(10)]
    teachers(world, school, *names)
    item = question()
    given = assign(admin, publish(admin, content(item)), roles=["TEACHER"], max_attempts=None)
    for name in names[:4]:
        answer(world, name, given, item)
    # A second attempt is not a second person.
    submit(world, "t3", given, {item["id"]: SECRET}, attempt=2)
    began(world, given, days=5, due_in=2)
    for name, days in (("t0", 5), ("t1", 2), ("t2", 1)):
        answered_on(world, name, now() - timedelta(days=days))

    found = get(admin, "today")
    assert found["survey"]["id"] == given["id"]
    assert (found["recipients"], found["submitted"]) == (10, 4)
    assert [day["total"] for day in found["days"]] == [1, 1, 1, 2, 3, 4]
    assert (found["today"], found["yesterday"]) == (1, 1)
    assert (found["days_running"], found["days_left"]) == (5, 2)
    # Two answers in the last three whole days, and two days to go.
    assert found["forecast"] == 5


@pytest.mark.parametrize("due_in", [None, 3])
def test_an_anonymous_survey_has_totals_only(world: World, due_in: int | None) -> None:
    admin, school = world.admin(answers=True), world.school()
    teachers(world, school, "t1", "t2")
    item = question()
    id_ = publish(admin, content(item), anonymity_mode="ANONYMOUS")
    given = assign(admin, id_, roles=["TEACHER"])
    answer(world, "t1", given, item)
    began(world, given, days=4, due_in=due_in)
    found = get(admin, "today")
    assert (found["recipients"], found["submitted"]) == (2, 1)
    assert found["days"] == []
    assert [found[key] for key in ("today", "yesterday", "forecast")] == [None] * 3
    only = get(admin, "areas")["schools"][0]
    assert (only["submitted"], only["week"], only["pace"]) == (1, None, None)


def test_attention_names_what_to_do_first(world: World) -> None:
    admin, (one, two) = world.admin(), two_schools(world)
    empty, headless = world.school("s3"), world.school("s4")
    person(world, "lonely", Role.TEACHER, headless)
    person(world, "new", Role.TEACHER, two, UserStatus.PENDING_APPROVAL)
    invited = person(world, "invited", Role.TEACHER, one)
    invited.email_verified_at = None
    invited.created_at = now() - timedelta(days=8)
    world.session.commit()
    item = question()
    given = assign(admin, publish(admin, content(item)), roles=["TEACHER"])
    answer(world, "teacher1", given, item)

    # Nobody is late on the first day.
    kinds = [item["kind"] for item in get(admin, "today")["attention"]]
    assert kinds == ["NO_DIRECTOR", "WAITING", "NOT_ENTERED"]

    began(world, given, days=8)
    place, _ = district(world, "Дальний район", two)
    found = get(admin, "today")
    assert [
        (item["kind"], item["urgent"], item["count"], [s["name_ky"] for s in item["schools"]])
        for item in found["attention"]
    ] == [
        ("SILENT_SCHOOLS", True, 2, ["s2", "s4"]),
        ("NO_DIRECTOR", True, 1, ["s4"]),
        ("WAITING", False, 1, []),
        ("NOT_ENTERED", False, 1, []),
    ]
    assert str(empty.id) not in str(found)
    assert (found["waiting"], found["waiting_days"]) == (1, 0)
    assert get(admin, "users", invited=True)["items"][0]["email"] == "invited@example.org"

    # The place narrows everything on the page.
    found = get(admin, "today", place_id=str(place.id))
    assert (found["recipients"], found["submitted"], found["waiting"]) == (1, 0, 1)
    assert [item["kind"] for item in found["attention"]] == ["SILENT_SCHOOLS", "WAITING"]

    # The button reaches only schools without a single answer.
    remind = f"{ADMIN}/{given['id']}/remind"
    silent = {"silent_schools": True}
    here = admin.post(remind, params=silent | {"place_id": str(place.id)})
    assert here.json() == {"reminded": 1}
    assert admin.post(remind, params=silent).json() == {"reminded": 1}
    assert admin.post(remind).json() == {"reminded": 1}  # the invited one in the first school


def test_a_page_without_surveys_still_works(world: World) -> None:
    admin = world.admin()
    found = get(admin, "today")
    assert (found["survey"], found["days"], found["attention"]) == (None, [], [])
    found = get(admin, "areas")
    assert (found["survey"], found["areas"], found["schools"]) == (None, [], [])


def test_closed_surveys_stay_among_the_areas_only(world: World) -> None:
    admin, _ = world.admin(), two_schools(world)
    given = assign(admin, publish(admin), roles=["TEACHER"])
    close(admin, given)
    assert get(admin, "today")["surveys"] == []
    path = f"{API}/admin/today"
    assert admin.get(path, params={"assignment_id": given["id"]}).status_code == 404
    assert get(admin, "areas", assignment_id=given["id"])["survey"]["status"] == "CLOSED"


def test_areas_compare_districts_positions_and_schools(world: World) -> None:
    admin, (one, two) = world.admin(), two_schools(world)
    near, _ = district(world, "Ближний район", one)
    far, _ = district(world, "Дальний район", two)
    item = question()
    everyone = ["TEACHER", "SCHOOL_DEPUTY", "DEVELOPMENT_SPECIALIST"]
    given = assign(admin, publish(admin, content(item)), roles=everyone)
    answer(world, "teacher1", given, item)
    answer(world, "deputy1", given, item)
    answer(world, "deputy2", given, item)
    began(world, given, days=20, due_in=1)
    answered_on(world, "deputy2", now() - timedelta(days=10))

    found = get(admin, "areas")
    assert (found["recipients"], found["submitted"]) == (5, 3)
    assert found["roles"] == ["SCHOOL_DEPUTY", "TEACHER", "DEVELOPMENT_SPECIALIST"]
    assert [
        (a["place"] and a["place"]["id"], a["submitted"], a["recipients"]) for a in found["areas"]
    ] == [(str(near.id), 2, 2), (str(far.id), 1, 2), (None, 0, 1)]
    assert {r["role"]: r["submitted"] for r in found["areas"][1]["roles"]} == {
        "SCHOOL_DEPUTY": 1,
        "TEACHER": 0,
    }
    # The furthest behind first; the finished one is not told to hurry.
    assert [
        (s["school"]["name_ky"], s["area_id"], s["week"], s["pace"]) for s in found["schools"]
    ] == [("s2", str(far.id), 0, "STUCK"), ("s1", str(near.id), 2, None)]

    found = get(admin, "areas", role="TEACHER")
    assert (found["recipients"], found["submitted"], len(found["roles"])) == (2, 1, 3)


def test_only_gorono_opens_the_dashboards(world: World) -> None:
    two_schools(world)
    for name in ("director1", "deputy1", "teacher1", "centre"):
        client = world.login(f"{name}@example.org")
        for page in ("today", "areas"):
            assert client.get(f"{API}/admin/{page}").status_code == 403
    assert world.client().get(f"{API}/admin/today").status_code == 401


def scaled(options: int, scale: str | None = "BEST_LAST", type_: str = "SINGLE_CHOICE") -> Json:
    return question(type_, options) | {"scale": scale}


def test_the_better_half_of_a_scale_leads(world: World) -> None:
    admin, school = world.admin(answers=True), world.school()
    teachers(world, school, "t1", "t2", "t3")
    up, down, plain, written = scaled(5), scaled(3, "BEST_FIRST"), scaled(3, None), question()
    given = assign(admin, publish(admin, content(up, down, plain, written)), roles=["TEACHER"])

    def pick(item: Json, index: int) -> str:
        return str(item["options"][index]["id"])

    for name, index in (("t1", 0), ("t2", 2), ("t3", 2)):
        body = {item["id"]: pick(item, index) for item in (up, down, plain)}
        submit(world, name, given, body | {written["id"]: "текст"})
    found = admin.get(f"{RESULTS}/{given['id']}").json()
    assert [q["leading"] for q in found["questions"]] == [
        [pick(up, 3), pick(up, 4)],
        [pick(down, 0)],
        [pick(plain, 2)],
        [],
    ]


def test_a_scale_can_be_set_after_publishing(world: World) -> None:
    admin = world.admin(answers=True)
    teachers(world, world.school(), "t1")
    item = question("SINGLE_CHOICE", 2)
    body = content(item)
    id_ = publish(admin, body)
    given = assign(admin, id_, roles=["TEACHER"])
    submit(world, "t1", given, {item["id"]: item["options"][0]["id"]})
    path = f"{RESULTS}/{given['id']}"
    assert admin.get(path).json()["questions"][0]["scale"] is None
    item["scale"] = "BEST_LAST"
    saved = admin.put(f"{SURVEYS}/{id_}", json=survey(body) | {"revision": 1})
    assert saved.is_success, saved.text
    shown = admin.get(path).json()["questions"][0]
    assert (shown["scale"], shown["leading"]) == ("BEST_LAST", [item["options"][1]["id"]])


@pytest.mark.parametrize("type_", ["SHORT_TEXT", "MULTIPLE_CHOICE"])
def test_a_scale_needs_a_single_answer(world: World, type_: str) -> None:
    body = content(scaled(0 if type_ == "SHORT_TEXT" else 2, type_=type_))
    assert world.admin().post(SURVEYS, json=survey(body)).status_code == 422


def two_waves(world: World, admin: TestClient, mode: str = "IDENTIFIED") -> tuple[Json, Json, Json]:
    """The same survey twice: the copy lost a question and got a new one."""
    school = world.school()
    teachers(world, school, "t1", "t2", "t3", "t4", "t5")
    kept, dropped, new = scaled(2), scaled(2), scaled(2)
    first = assign(
        admin, publish(admin, content(kept, dropped), anonymity_mode=mode), roles=["TEACHER"]
    )
    second_id = publish(admin, content(kept, new), code="copy", anonymity_mode=mode)
    second = assign(admin, second_id, roles=["TEACHER"])
    for number in range(1, 6):
        good, bad = kept["options"][1]["id"], kept["options"][0]["id"]
        submit(
            world,
            f"t{number}",
            first,
            {kept["id"]: good if number == 1 else bad, dropped["id"]: dropped["options"][0]["id"]},
        )
        submit(world, f"t{number}", second, {kept["id"]: good, new["id"]: new["options"][0]["id"]})
    began(world, first, days=365)
    return first, second, kept


def test_results_are_compared_with_the_same_questions_before(world: World) -> None:
    admin = world.admin(answers=True)
    first, second, _ = two_waves(world, admin)
    path = f"{RESULTS}/{second['id']}"
    found = admin.get(path).json()
    assert (found["earlier"], found["compared_with"]) == ([], None)  # the first is still open
    close(admin, first)
    found = admin.get(path).json()
    assert [item["id"] for item in found["earlier"]] == [first["id"]]
    assert found["compared_with"] == first["id"]
    assert [q["before"] for q in found["questions"]] == [{"answered": 5, "count": 1}, None]
    # Looking at the earlier answers is recorded too.
    viewed = [e.entity_id for e in world.audit() if e.action == "results.viewed"]
    assert str(first["id"]) in map(str, viewed)
    # The earlier survey itself has nothing before it.
    assert admin.get(f"{RESULTS}/{first['id']}").json()["earlier"] == []
    response = admin.get(path, params={"compare_with": second["id"]})
    assert response.status_code == 404


def test_comparing_never_opens_hidden_results(world: World) -> None:
    holder, plain = world.admin(answers=True), world.admin("plain@example.org")
    first, second, _ = two_waves(world, holder, "ANONYMOUS")
    path = f"{RESULTS}/{second['id']}"
    close(holder, second)
    # Over, but not closed: its totals are still secret.
    began(world, first, days=365, due_in=-1)
    for client in (holder, plain):
        found = client.get(path).json()
        assert (found["earlier"], found["districts"]) == ([], [])
        assert client.get(path, params={"compare_with": first["id"]}).status_code == 404
    close(holder, first)
    assert plain.get(path).json()["compared_with"] == first["id"]


def test_districts_are_shown_only_to_those_who_may_narrow(world: World) -> None:
    holder, plain = world.admin(answers=True), world.admin("plain@example.org")
    one, two = world.school("s1"), world.school("s2")
    teachers(world, one, "t1", "t2", "t3")
    teachers(world, two, "t4", "t5")
    near, _ = district(world, "Ближний район", one)
    far, _ = district(world, "Дальний район", two)
    item = scaled(2)
    given = assign(holder, publish(holder, content(item)), roles=["TEACHER"])
    for number in range(1, 6):
        submit(world, f"t{number}", given, {item["id"]: item["options"][number % 2]["id"]})
    close(holder, given)
    path = f"{RESULTS}/{given['id']}"
    assert [
        (d["place"]["id"], d["responses"], d["shares"][item["id"]])
        for d in holder.get(path).json()["districts"]
    ] == [
        (str(near.id), 3, {"answered": 3, "count": 2}),
        (str(far.id), 2, {"answered": 2, "count": 1}),
    ]
    found = plain.get(path).json()
    assert (found["hidden"], found["districts"]) == (None, [])
