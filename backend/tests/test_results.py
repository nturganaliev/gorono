import csv
import io
import sys
import zipfile
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app import cli
from app.models import Place, School, SurveyResponse
from app.models.enums import Role
from app.services import results
from app.services.export import to_csv, to_xlsx
from tests.test_assignments import ADMIN, MINE, assign, publish
from tests.test_surveys import Json, content, question
from tests.world import API, World

pytestmark = pytest.mark.integration
RESULTS = f"{API}/admin/results"


def submit(world: World, name: str, assignment: Json, answers: Json, attempt: int = 1) -> None:
    client = world.login(f"{name}@example.org")
    body = {"attempt": attempt, "answers": answers}
    response = client.post(f"{MINE}/{assignment['id']}/submit", json=body)
    assert response.status_code == 204, response.text


def close(admin: TestClient, assignment: Json) -> None:
    body = {"status": "CLOSED", "due_at": None}
    assert admin.put(f"{ADMIN}/{assignment['id']}", json=body).is_success


def teachers(world: World, school: School, *names: str) -> None:
    for name in names:
        world.user(f"{name}@example.org", Role.TEACHER, school)


def get(client: TestClient, assignment: Json, **params: Any) -> Json:
    response = client.get(f"{RESULTS}/{assignment['id']}", params=params)
    assert response.status_code == 200, response.text
    found: Json = response.json()
    return found


def export(client: TestClient, assignment: Json, kind: str, format_: str, **params: Any) -> Any:
    query = {"kind": kind, "format": format_} | params
    return client.get(f"{RESULTS}/{assignment['id']}/export", params=query)


def rows(data: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig")), delimiter=";"))


def test_anonymous_results_wait_for_closing_and_five_people(world: World) -> None:
    # Even for an administrator who may see individual answers.
    admin, school = world.admin(answers=True), world.school()
    names = ["t1", "t2", "t3", "t4", "t5"]
    teachers(world, school, *names)
    choice, written = question("SINGLE_CHOICE", 2), question()
    id_ = publish(admin, content(choice, written), anonymity_mode="ANONYMOUS")
    few, enough = (assign(admin, id_, roles=["TEACHER"], max_attempts=None) for _ in range(2))
    # Written in this order, so an unsorted list would show who wrote what.
    texts = {"t1": "яблоко", "t2": "Арбуз", "t3": "груша", "t4": "вишня", "t5": "банан"}

    def answers(name: str) -> Json:
        chosen = choice["options"][name in {"t1", "t2"}]["id"]
        return {choice["id"]: chosen, written["id"]: texts[name]}

    for attempt in range(1, 6):  # five answers, but from one person
        submit(world, "t1", few, answers("t1"), attempt)
    for name in names:
        submit(world, name, enough, answers(name))

    for given in (few, enough):
        found = get(admin, given)
        assert (found["hidden"], found["questions"], found["responses"]) == ("NOT_CLOSED", [], 0)
        assert export(admin, given, "summary", "csv").json()["code"] == "results_hidden"
        paused = {"status": "PAUSED", "due_at": None}
        admin.put(f"{ADMIN}/{given['id']}", json=paused)
        assert get(admin, given)["hidden"] == "NOT_CLOSED"
        close(admin, given)

    assert get(admin, few)["hidden"] == "TOO_FEW"
    assert get(admin, few)["questions"] == []
    assert export(admin, few, "summary", "xlsx").status_code == 409
    found = get(admin, enough)
    assert (found["hidden"], found["detailed"], found["responses"]) == (None, False, 5)
    assert [option["count"] for option in found["questions"][0]["options"]] == [3, 2]
    assert found["questions"][1]["texts"] == ["Арбуз", "банан", "вишня", "груша", "яблоко"]

    # Nothing breaks the group up or shows a whole answer.
    path = f"{RESULTS}/{enough['id']}"
    assert admin.get(path, params={"school_id": str(school.id)}).status_code == 403
    assert admin.get(path, params={"role": "TEACHER"}).status_code == 403
    assert admin.get(f"{path}/answers").status_code == 403
    assert export(admin, enough, "answers", "csv").status_code == 403
    assert export(admin, enough, "summary", "csv", role="TEACHER").status_code == 403
    table = rows(export(admin, enough, "summary", "csv").content)
    assert [row[2:4] for row in table[1:3]] == [["Вариант 0 ru", "3"], ["Вариант 1 ru", "2"]]
    assert [row[2] for row in table[3:]] == found["questions"][1]["texts"]


def named_survey(world: World, admin: TestClient) -> tuple[Json, Json, Json, School, School]:
    one, two = world.school("s1"), world.school("s2")
    teachers(world, one, "t1", "t2", "t3")
    teachers(world, two, "t4", "t5")
    world.user("d1@example.org", Role.SCHOOL_DIRECTOR, one)
    many, written = question("MULTIPLE_CHOICE", 3), question("LONG_TEXT")
    body = content(many, written)
    given = assign(admin, publish(admin, body), school_ids=[str(one.id), str(two.id)])
    a, b, c = (option["id"] for option in many["options"])
    for name, chosen in {"t1": [a, b], "t2": [a], "t3": [c], "t4": [a, c], "t5": [b]}.items():
        submit(world, name, given, {many["id"]: chosen, written["id"]: f"пишет {name}"})
    return given, many, written, one, two


def test_named_answers_need_a_permission_and_are_audited(world: World) -> None:
    admin, plain = world.admin(answers=True), world.admin("plain@example.org")
    given, _, written, one, _ = named_survey(world, admin)
    # Saved but not sent: nobody else may read it.
    draft = {"attempt": 1, "answers": {written["id"]: "черновик"}}
    director = world.login("d1@example.org")
    assert director.put(f"{MINE}/{given['id']}/draft", json=draft).status_code == 204
    path = f"{RESULTS}/{given['id']}"

    found = get(admin, given)
    assert (found["detailed"], found["responses"]) == (True, 5)
    assert (found["recipients"], found["started"], found["submitted"]) == (6, 1, 5)
    assert [option["count"] for option in found["questions"][0]["options"]] == [3, 2, 2]
    assert found["questions"][1]["texts"] == [f"пишет t{n}" for n in range(1, 6)]
    school = get(admin, given, school_id=str(one.id), role="TEACHER")
    assert (school["recipients"], school["responses"]) == (3, 3)
    assert school["questions"][1]["texts"] == ["пишет t1", "пишет t2", "пишет t3"]

    first = admin.get(f"{path}/answers", params={"limit": 3}).json()
    rest = admin.get(f"{path}/answers", params={"limit": 3, "page": 2}).json()
    assert first["total"] == 5
    listed = first["items"] + rest["items"]
    assert len({row["id"] for row in listed}) == 5
    one_answer = admin.get(f"{path}/answers/{listed[-1]['id']}").json()
    assert one_answer["answers"][written["id"]] == "пишет t1"
    draft_id = world.session.scalars(
        select(SurveyResponse.id).where(SurveyResponse.submitted_at.is_(None))
    ).one()
    assert admin.get(f"{path}/answers/{draft_id}").status_code == 404
    other = assign(admin, publish(admin, code="other"), roles=["TEACHER"])
    foreign = f"{RESULTS}/{other['id']}/answers/{listed[0]['id']}"
    assert admin.get(foreign).status_code == 404

    assert get(plain, given)["hidden"] == "NOT_CLOSED"
    close(admin, given)
    limited = plain.get(path)
    assert "пишет" not in limited.text
    assert limited.json()["detailed"] is False
    assert limited.json()["questions"][1] | {"id": None, "text": None} == {
        "id": None,
        "type": "LONG_TEXT",
        "text": None,
        "answered": 5,
        "options": [],
        "texts": None,
        "scale": None,
        "leading": [],
        "average_points": None,
        "maximum_points": None,
        "right": None,
        "before": None,
    }
    assert "пишет" not in export(plain, given, "summary", "csv").content.decode("utf-8-sig")
    assert plain.get(path, params={"school_id": str(one.id)}).status_code == 403
    assert plain.get(f"{path}/answers").status_code == 403
    assert plain.get(f"{path}/answers/{listed[0]['id']}").status_code == 403
    assert export(plain, given, "answers", "xlsx").status_code == 403

    events = [e for e in world.audit() if e.action.startswith("results.")]
    assert [e.action for e in events] == [
        "results.viewed",
        "results.viewed",
        "results.answer_viewed",
        "results.exported",
    ]
    assert events[-1].details == {"kind": "summary", "format": "csv"}
    assert all("пишет" not in str(e.details) for e in events)


def test_named_answers_can_be_exported(world: World) -> None:
    admin = world.admin(answers=True)
    given, _, _, one, _ = named_survey(world, admin)
    table = rows(export(admin, given, "answers", "csv", school_id=str(one.id)).content)
    assert table[0][:4] == ["ФИО", "Школа", "Должность", "Попытка"]
    assert [row[5:] for row in table[1:]] == [
        ["Вариант 0 ru; Вариант 1 ru", "пишет t1"],
        ["Вариант 0 ru", "пишет t2"],
        ["Вариант 2 ru", "пишет t3"],
    ]
    assert table[1][:4] == ["Иванова Айгуль", "Школа s1", "Преподаватель", "1"]
    kyrgyz = export(admin, given, "answers", "xlsx", locale="ky")
    with zipfile.ZipFile(io.BytesIO(kyrgyz.content)) as book:
        strings = book.read("xl/sharedStrings.xml").decode()
    assert "Мугалим" in strings and "Вариант 1 ky" in strings and "пишет t5" in strings
    assert kyrgyz.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("text", ["=1+1", "+996700", "-2", "@SUM(A1)", " =HYPERLINK(1)", "\t=1"])
def test_exports_never_contain_formulas(text: str) -> None:
    assert rows(to_csv([[text, "ok; да", 5]])) == [[f"'{text}", "ok; да", "5"]]
    assert rows(to_csv([[12.5]])) == [["12,5"]]
    with zipfile.ZipFile(io.BytesIO(to_xlsx([["head"], [text]]))) as book:
        assert "<f>" not in book.read("xl/worksheets/sheet1.xml").decode()


def test_long_lists_of_texts_are_cut_on_the_page_only(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(results, "SHOWN_TEXTS", 2)
    admin = world.admin(answers=True)
    given, *_ = named_survey(world, admin)
    [_, written] = get(admin, given)["questions"]
    assert (written["answered"], len(written["texts"])) == (5, 2)
    assert "пишет t5" in export(admin, given, "summary", "csv").content.decode("utf-8-sig")


def test_overview_counts_by_school_role_and_period(world: World) -> None:
    admin = world.admin()
    given, _, _, one, two = named_survey(world, admin)
    assign(admin, publish(admin, code="later"), roles=["TEACHER"], opens_at="2090-01-01T00:00:00Z")

    def listed(**params: Any) -> list[tuple[str, int, int]]:
        found = admin.get(RESULTS, params=params).json()
        return [(r["id"], r["recipients"], r["submitted"]) for r in found]

    assert listed() == [(given["id"], 6, 5)]
    assert listed(school_id=str(two.id)) == [(given["id"], 2, 2)]
    assert listed(school_id=str(one.id), role="SCHOOL_DIRECTOR") == [(given["id"], 1, 0)]
    assert listed(role="DEVELOPMENT_SPECIALIST") == []
    assert listed(opened_from="2090-01-01T00:00:00+06:00") == []
    assert listed(opened_to="2020-01-01T00:00:00+06:00") == []
    assert admin.get(f"{RESULTS}/{uuid4()}").status_code == 404


def test_access_to_answers_is_given_by_someone_who_has_it(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    holder, plain = world.admin(answers=True), world.admin("plain@example.org")
    third = world.user("third@example.org", Role.GORONO_ADMIN)
    school = world.school()
    teacher = world.user("t@example.org", Role.TEACHER, school)

    def allow(client: TestClient, user_id: object, allowed: bool = True) -> int:
        path = f"{API}/admin/users/{user_id}/answers-access"
        return client.put(path, json={"allowed": allowed}).status_code

    me = plain.get(f"{API}/auth/me").json()
    assert allow(plain, me["id"]) == allow(plain, third.id) == 403
    assert allow(holder, holder.get(f"{API}/auth/me").json()["id"]) == 409
    assert allow(holder, teacher.id) == 409
    assert allow(holder, me["id"]) == 200
    assert plain.get(f"{API}/auth/me").json()["membership"]["can_view_answers"] is True
    assert allow(holder, me["id"], allowed=False) == 200
    assert allow(plain, third.id) == 403

    # Losing the role loses the access, and getting the role back does not return it.
    assert allow(holder, third.id) == 200
    path = f"{API}/admin/users/{third.id}/membership"
    holder.put(path, json={"role": "TEACHER", "school_id": str(school.id)})
    back = holder.put(path, json={"role": "GORONO_ADMIN"}).json()
    assert back["membership"]["can_view_answers"] is False
    actions = [e.action for e in world.audit() if "answers" in e.action]
    assert actions == ["user.answers_granted", "user.answers_revoked", "user.answers_granted"]

    monkeypatch.setattr(sys, "argv", ["cli", "grant-answers", "--email", "Third@example.org"])
    cli.main()
    third_login = world.login("third@example.org")
    assert third_login.get(f"{API}/auth/me").json()["membership"]["can_view_answers"] is True
    monkeypatch.setattr(sys, "argv", ["cli", "grant-answers", "--email", "t@example.org"])
    with pytest.raises(SystemExit):
        cli.main()


def test_the_list_says_what_can_be_downloaded(world: World) -> None:
    holder, plain = world.admin(answers=True), world.admin("plain@example.org")
    given, *_ = named_survey(world, holder)

    def state(client: TestClient) -> tuple[bool, str | None]:
        [row] = client.get(RESULTS).json()
        return row["detailed"], row["hidden"]

    assert state(holder) == (True, None)
    assert state(plain) == (False, "NOT_CLOSED")
    assert export(plain, given, "summary", "xlsx").status_code == 409
    world.session.execute(text("UPDATE survey_assignments SET status = 'CLOSED'"))
    world.session.commit()
    assert state(plain) == (False, None)
    assert export(plain, given, "summary", "xlsx").status_code == 200
    assert export(plain, given, "answers", "xlsx").status_code == 403


def test_a_place_narrows_results_only_for_those_who_see_answers(world: World) -> None:
    holder, plain = world.admin(answers=True), world.admin("plain@example.org")
    given, _, _, _, two = named_survey(world, holder)
    place = Place(name_ru="Тестовый город", name_ky="Тест шаары")
    world.session.add(place)
    world.session.flush()
    world.session.execute(
        text("UPDATE schools SET place_id = :place WHERE id = :school"),
        {"place": place.id, "school": two.id},
    )
    world.session.commit()

    def same(path: str) -> bool:
        by_place = holder.get(path, params={"place_id": str(place.id)}).json()
        return bool(by_place == holder.get(path, params={"school_id": str(two.id)}).json())

    own = f"{RESULTS}/{given['id']}"
    assert same(RESULTS) and same(own) and same(f"{own}/answers")
    assert holder.get(RESULTS, params={"place_id": str(place.id)}).json()[0]["recipients"] == 2
    # Otherwise one place could be subtracted from the whole.
    world.session.execute(text("UPDATE survey_assignments SET status = 'CLOSED'"))
    world.session.commit()
    narrowed = {"place_id": str(place.id), "kind": "summary", "format": "xlsx"}
    for path in (own, f"{own}/export"):
        assert plain.get(path, params=narrowed).status_code == 403
