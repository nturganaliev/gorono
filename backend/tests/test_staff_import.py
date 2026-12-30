import base64
import io
import zipfile
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import DEFUSEDXML, Workbook, load_workbook

from app.models import Place
from app.models.enums import Role
from app.services import staff_import
from tests.world import API, World, link_token

pytestmark = pytest.mark.integration

IMPORT = f"{API}/admin/users/import"
HEAD = ["Фамилия", "Имя", "Отчество", "Должность", "Школа", "Email", "Язык писем"]
GOOD = ["Асанова", "Айгүл", None, "Преподаватель", "Школа s1", "a@example.org", "Кыргызча"]


def excel(*rows: list[Any]) -> bytes:
    book = Workbook()
    for row in rows:
        book.active.append(row)
    file = io.BytesIO()
    book.save(file)
    return file.getvalue()


def check(admin: TestClient, data: bytes) -> Any:
    headers = {"Content-Type": "application/octet-stream"}
    return admin.post(f"{IMPORT}/check", content=data, headers=headers).json()


def test_people_from_a_file_are_checked_then_invited(world: World) -> None:
    school, admin = world.school(), world.admin()
    centre = ["Осмонов", "Бакыт", "", "специалист центра  развития", "", "B@Example.org", None]
    rows = check(admin, excel(["Список сотрудников"], HEAD, GOOD, [None] * 7, centre))
    assert [(r["number"], r["problems"]) for r in rows] == [(3, []), (5, [])]
    people = [row["person"] for row in rows]
    assert people[0]["school_id"] == str(school.id)
    assert (people[0]["locale"], people[1]["locale"]) == ("ky", "ru")
    assert (people[1]["email"], people[1]["school_id"]) == ("b@example.org", None)
    assert admin.get(f"{API}/admin/users", params={"role": "TEACHER"}).json()["items"] == []

    answer = admin.post(IMPORT, json={"people": people})
    assert (answer.status_code, answer.json()) == (201, {"invited": 2})
    assert len(world.queued) == 2
    message = world.deliver()
    data = {"token": link_token(message), "password": "a brand new password"}
    assert world.client().post(f"{API}/auth/password/reset", json=data).status_code == 204
    world.login("b@example.org", "a brand new password")
    assert [e.action for e in world.audit()].count("user.invited") == 2


def test_every_problem_is_named(world: World) -> None:
    world.school()
    world.user("known@example.org", school=world.school("s2"))
    admin = world.admin()

    def row(**changes: Any) -> list[Any]:
        names = ["last", "first", "middle", "role", "school", "email", "locale"]
        return [changes.get(name, value) for name, value in zip(names, GOOD, strict=True)]

    rows = check(
        admin,
        excel(
            HEAD,
            row(last=None),
            row(email="not an email"),
            row(email="known@example.org"),
            row(role="Директор школы", email="c@example.org"),
            row(role="Учитель", school="Школа 77", email="i@example.org"),
            row(school="Школа 77", email="d@example.org"),
            row(role="Специалист центра развития", email="e@example.org"),
            row(locale="English", email="f@example.org"),
            row(first="x" * 101, email="g@example.org"),
            row(school="s2", role="Завуч", email="h@example.org"),
        ),
    )
    assert [r["problems"] for r in rows] == [
        ["last_name"],
        ["email"],
        ["email_taken"],
        ["role"],
        ["role", "school"],
        ["school"],
        ["school_not_needed"],
        ["locale"],
        ["first_name"],
        [],
    ]
    assert [r["person"] is None for r in rows] == [True] * 9 + [False]
    twice = check(admin, excel(HEAD, GOOD, row(email="A@example.org")))
    assert [r["problems"] for r in twice] == [["email_twice"]] * 2


def test_a_file_cannot_bring_a_second_director(world: World) -> None:
    world.user("head@example.org", Role.SCHOOL_DIRECTOR, world.school("s1"))
    world.school("s2")
    world.school("s3")
    admin = world.admin()

    def director(school: str, email: str) -> list[Any]:
        return ["Асанова", "Айгүл", None, "Директор", school, email, "Русский"]

    people = [("s1", "a"), ("s2", "b"), ("s2", "c"), ("s3", "d")]
    rows = check(
        admin, excel(HEAD, *(director(code, f"{name}@example.org") for code, name in people))
    )
    twice = ["director_twice"]
    assert [r["problems"] for r in rows] == [["director_taken"], twice, twice, []]
    assert [r["person"] is None for r in rows] == [True, True, True, False]


def test_nobody_is_invited_if_one_person_cannot_be(world: World) -> None:
    world.school()
    admin = world.admin()
    person = check(admin, excel(HEAD, GOOD))[0]["person"]
    people = [person | {"email": "new@example.org"}, person, person]
    answer = admin.post(IMPORT, json={"people": people})
    assert (answer.status_code, answer.json()["code"]) == (409, "email_taken")
    assert world.queued == []
    assert admin.get(f"{API}/admin/users", params={"role": "TEACHER"}).json()["items"] == []
    administrator = person | {"role": "GORONO_ADMIN", "school_id": None}
    assert admin.post(IMPORT, json={"people": [administrator]}).status_code == 422


def test_files_that_cannot_be_used(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    admin = world.admin()
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as file:
        file.writestr("a.txt", "text")
    assert check(admin, b"just text")["code"] == "file_unreadable"
    assert check(admin, archive.getvalue())["code"] == "file_unreadable"
    assert check(admin, excel(["Имя", "Телефон"], ["А", "1"]))["code"] == "file_columns"
    assert check(admin, excel(HEAD))["code"] == "file_empty"
    assert check(admin, excel(HEAD, *[GOOD] * 501))["code"] == "file_too_many"
    monkeypatch.setattr(staff_import, "MAX_UNPACKED", 1000)
    assert check(admin, excel(HEAD, GOOD))["code"] == "file_too_large"
    assert DEFUSEDXML


@pytest.mark.parametrize("locale", ["ru", "ky"])
def test_a_filled_template_is_understood(world: World, locale: str) -> None:
    world.school()
    admin = world.admin()
    answer = admin.get(f"{IMPORT}/template", params={"locale": locale})
    book = load_workbook(io.BytesIO(answer.content))
    people, lists = book.worksheets
    role, _, school, language, _ = (cell.value for cell in lists[2])
    people.append(["Асанова", "Айгүл", None, role, None, school, "a@example.org", language])
    file = io.BytesIO()
    book.save(file)
    [row] = check(admin, file.getvalue())
    assert (row["number"], row["problems"]) == (2, [])
    assert len(people.data_validations.dataValidation) == 4


@pytest.mark.parametrize("locale", ["ru", "ky"])
def test_a_district_shortens_the_schools_and_is_checked(world: World, locale: str) -> None:
    def place(name: str) -> Place:
        return world.session.query(Place).filter_by(name_ru=name).one()

    places = {"s1": "Кочкорка", "s2": "город Нарын", "s3": "Кочкорский район"}
    schools = {code: world.school(code) for code in [*places, "s4"]}
    for code, name in places.items():
        schools[code].place_id = place(name).id
    world.session.commit()
    kochkor, city = (
        str(getattr(place(name), f"name_{locale}")) for name in ("Кочкорский район", "город Нарын")
    )
    admin = world.admin()
    answer = admin.get(f"{IMPORT}/template", params={"locale": locale})
    book = load_workbook(io.BytesIO(answer.content))
    people, lists = book.worksheets
    lines = [[cell.value or "" for cell in row] for row in lists.iter_rows(min_row=2)]
    assert sorted(filter(None, (line[1] for line in lines))) == sorted([kochkor, city])
    listed = [line[4] for line in lines if line[2]]
    assert sorted(listed) == sorted([kochkor, kochkor, city, ""])
    assert listed[-1] == ""
    assert abs(listed.index(kochkor) - (len(listed) - 1 - listed[::-1].index(kochkor))) == 1

    for n, (district, school) in enumerate(
        [(kochkor, "s1"), (kochkor.upper(), "s3"), (city, "s1"), ("Район", "s1"), (city, "s9")]
    ):
        role = lines[0][0]
        people.append(["Асанова", "Айгүл", None, role, district, school, f"{n}@example.org"])
    people.append([None, None, None, None, city])
    file = io.BytesIO()
    book.save(file)
    rows = check(admin, file.getvalue())
    assert [row["problems"] for row in rows] == [[], [], ["district"], ["district"], ["school"]]


def many(world: World, *codes: str) -> list[dict[str, Any]]:
    return [
        {
            "email": f"{code}@example.org",
            "last_name": f"Асанов{code}",
            "first_name": "Бакыт",
            "role": "TEACHER",
            "school_id": str(world.school(code).id),
            "locale": "ky",
        }
        for code in codes
    ]


def test_people_from_a_file_may_get_passwords_to_pass_on(world: World) -> None:
    admin, people = world.admin(), many(world, "s1", "s2")
    answer = admin.post(f"{IMPORT}/with-passwords", json={"people": people})
    assert (answer.status_code, answer.headers["Cache-Control"]) == (201, "no-store")
    assert world.queued == []  # nobody is written to
    body = answer.json()
    passwords = [one["password"] for one in body["people"]]
    assert len(set(passwords)) == 2

    sheet = load_workbook(io.BytesIO(base64.b64decode(body["file"]))).active
    rows = list(sheet.iter_rows(values_only=True))
    assert rows[0][3:5] == ("Email", "Временный пароль")
    assert [row[3:5] for row in rows[1:]] == [
        ("s1@example.org", passwords[0]),
        ("s2@example.org", passwords[1]),
    ]
    assert passwords[0] in rows[1][5]
    assert "Убактылуу сырсөз" in rows[1][5]  # in the language of that person

    client = world.login("s1@example.org", passwords[0])
    assert client.get(f"{API}/auth/me").json()["must_change_password"] is True
    assert client.get(f"{API}/assignments").json()["code"] == "password_change_required"
    events = world.audit()
    assert [e.action for e in events].count("user.added") == 2
    assert not any(p in str(e.details) for e in events for p in passwords)

    again = admin.post(f"{IMPORT}/with-passwords", json={"people": people})
    assert (again.status_code, again.json()["code"]) == (409, "email_taken")


def test_everyone_who_has_not_entered_gets_a_password_or_a_letter(world: World) -> None:
    admin, people = world.admin(), many(world, "s1", "s2", "s3")
    assert admin.post(IMPORT, json={"people": people}).status_code == 201
    old_link = link_token(world.deliver())  # to s3
    world.user("works@example.org", school=world.school("s4"))
    waiting = f"{API}/admin/users/temporary-passwords"

    only = {"school_id": people[0]["school_id"]}
    chosen = admin.post(waiting, params=only, json={"change_at_login": False}).json()["people"]
    assert [one["email"] for one in chosen] == ["s1@example.org"]
    entered = world.login("s1@example.org", chosen[0]["password"])
    assert entered.get(f"{API}/auth/me").json()["must_change_password"] is False

    answer = admin.post(waiting, json={})
    assert answer.headers["Cache-Control"] == "no-store"
    emails = [one["email"] for one in answer.json()["people"]]
    assert emails == ["s2@example.org", "s3@example.org"]  # not those already at work
    data = {"token": old_link, "password": "a brand new password"}
    assert world.client().post(f"{API}/auth/password/reset", json=data).status_code == 400

    sent = admin.post(f"{API}/admin/users/invitations", params={"q": "s3"})
    assert sent.json() == {"invited": 1}
    assert world.deliver()["To"] == "s3@example.org"
    nobody = admin.post(waiting, params=only, json={})
    assert (nobody.status_code, nobody.json()["code"]) == (409, "nobody_waiting")


def test_administrators_never_get_passwords_from_the_list(world: World) -> None:
    admin = world.admin()
    new = {"email": "boss@example.org", "last_name": "А", "first_name": "Б", "locale": "ru"}
    assert admin.post(f"{API}/admin/users", json=new | {"role": "GORONO_ADMIN"}).is_success
    answer = admin.post(f"{API}/admin/users/temporary-passwords", json={})
    assert answer.json()["code"] == "nobody_waiting"
