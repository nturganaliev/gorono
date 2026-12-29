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
