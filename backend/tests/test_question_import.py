import datetime
import io
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.models.enums import Role
from app.services import question_import
from tests.test_staff_import import excel
from tests.test_surveys import SURVEYS, Json, content, question, survey
from tests.world import World

pytestmark = pytest.mark.integration
HEAD = ["Вопрос", "Вариант A", "Вариант B", "Вариант C", "Вариант D"]
FILE = {"Content-Type": "application/octet-stream"}


def draft(admin: TestClient, *questions: Json, languages: tuple[str, ...] = ("ru",)) -> Json:
    body = survey(content(*questions, languages=languages), code=uuid4().hex[:8])
    created: Json = admin.post(SURVEYS, json=body).json()
    return created


def check(admin: TestClient, to: Json, data: bytes) -> Json:
    answer = admin.post(f"{SURVEYS}/{to['id']}/questions/check", content=data, headers=FILE)
    found: Json = answer.json()
    return found


def confirm(admin: TestClient, to: Json, data: bytes, checked: Json) -> Any:
    params = {"digest": checked["digest"], "revision": checked["revision"]}
    path = f"{SURVEYS}/{to['id']}/questions/import"
    return admin.post(path, content=data, headers=FILE, params=params)


def texts(found: Json) -> list[str]:
    return [q["text"]["ru"] for s in found["content"]["sections"] for q in s["questions"]]


def test_questions_are_shown_first_and_then_added(world: World) -> None:
    admin = world.admin()
    to = draft(admin, question())
    data = excel(["Анкета"], HEAD, ["Первый?", "да", "нет"], [None], ["Второй?", 1, 2.0, "3", "4"])
    checked = check(admin, to, data)
    assert [(r["number"], r["state"], len(r["options"])) for r in checked["rows"]] == [
        (3, "NEW", 2),
        (5, "NEW", 4),
    ]
    assert admin.get(f"{SURVEYS}/{to['id']}").json() == to  # looking changes nothing

    answer = confirm(admin, to, data, checked)
    assert answer.status_code == 201, answer.text
    done = answer.json()
    assert (done["total"], done["imported"], done["skipped"]) == (2, 2, 0)
    assert texts(done["survey"]) == ["Вопрос ru", "Первый?", "Второй?"]
    added = done["survey"]["content"]["sections"][0]["questions"][2]
    assert (added["type"], added["required"]) == ("SINGLE_CHOICE", True)
    assert [option["text"]["ru"] for option in added["options"]] == ["1", "2", "3", "4"]
    assert done["survey"]["problems"] == []
    [event] = [e for e in world.audit() if e.action == "survey.questions_imported"]
    assert event.details == {"count": 2}  # no question text in the log


def test_the_same_file_twice_adds_nothing(world: World) -> None:
    admin = world.admin()
    to = draft(admin)
    data = excel(HEAD, ["Первый?", "да", "нет"], ["первый? ", "Нет", "Да"], ["Второй?", "а", "б"])
    first = check(admin, to, data)
    assert [r["state"] for r in first["rows"]] == ["NEW", "DUPLICATE", "NEW"]
    done = confirm(admin, to, data, first).json()
    assert (done["imported"], done["skipped"]) == (2, 1)
    assert confirm(admin, to, data, first).json()["code"] == "edit_conflict"
    again = check(admin, to, data)
    assert {r["state"] for r in again["rows"]} == {"DUPLICATE"}
    assert confirm(admin, to, data, again).json()["code"] == "import_nothing"
    other = excel(HEAD, ["Первый?", "да", "нет", "не знаю"])
    assert [r["state"] for r in check(admin, to, other)["rows"]] == ["SIMILAR"]
    assert len(texts(admin.get(f"{SURVEYS}/{to['id']}").json())) == 2


def test_one_bad_row_stops_the_whole_file(world: World) -> None:
    admin = world.admin()
    to = draft(admin, question())
    data = excel(
        HEAD,
        ["Хороший?", "да", "нет"],
        [None, "да", "нет"],
        ["Мало?", "да"],
        ["Пропуск?", "да", None, "нет"],
        ["Повтор?", "да", "ДА"],
        ["Формула?", "=1+1", "нет"],
        ["Дата?", datetime.date(2026, 2, 1), "нет"],
        ["Длинный?", "x" * 1001, "нет"],
    )
    checked = check(admin, to, data)
    assert [(r["number"], r["problems"]) for r in checked["rows"]] == [
        (2, []),
        (3, ["question_text_missing"]),
        (4, ["too_few_options"]),
        (5, ["option_gap"]),
        (6, ["options_repeat"]),
        (7, ["formula"]),
        (8, ["date"]),
        (9, ["too_long"]),
    ]
    assert confirm(admin, to, data, checked).json()["code"] == "import_invalid"
    assert admin.get(f"{SURVEYS}/{to['id']}").json() == to


def test_only_the_checked_file_goes_into_the_checked_draft(world: World) -> None:
    admin = world.admin()
    to = draft(admin, question())
    data, other = (excel(HEAD, [text, "да", "нет"]) for text in ("Один?", "Другой?"))
    checked = check(admin, to, data)
    assert confirm(admin, to, other, checked).json()["code"] == "file_changed"
    late = checked | {"revision": 7}
    assert confirm(admin, to, data, late).json()["code"] == "edit_conflict"
    assert admin.get(f"{SURVEYS}/{to['id']}").json() == to


def test_both_languages_have_their_own_columns(world: World) -> None:
    admin = world.admin()
    to = draft(admin, languages=("ru", "ky"))
    head = ["Question (RU)", "Question (KY)", "Option A (RU)", "Option A (KY)", "Option B (RU)"]
    assert check(admin, to, excel(head))["code"] == "file_columns"
    head.append("Вариант В (KY)")  # typed with a Russian В
    good = ["Да?", "Ооба?", "да", "ооба", "нет", "жок"]
    checked = check(admin, to, excel(head, good, [*good[:5], None]))
    assert [r["problems"] for r in checked["rows"]] == [[], ["option_text_missing"]]
    assert checked["rows"][0]["options"][1] == {"ru": "нет", "ky": "жок"}
    assert check(admin, to, excel(HEAD, ["Да?", "да", "нет"]))["code"] == "file_columns"


@pytest.mark.parametrize("languages", [("ru",), ("ru", "ky")])
def test_the_template_can_be_filled_in_and_loaded(world: World, languages: tuple[str]) -> None:
    admin = world.admin()
    to = draft(admin, languages=languages)
    for locale in ("ru", "ky"):
        path = f"{SURVEYS}/{to['id']}/questions/template"
        file = admin.get(path, params={"locale": locale}).content
        book = load_workbook(io.BytesIO(file))
        sheet, notes = book.worksheets
        width = 5 * len(languages)
        assert sheet.max_column == width
        assert check(admin, to, file)["code"] == "file_no_questions"  # the example is not data
        lines = [[cell.value for cell in row] for row in notes.iter_rows()]
        assert lines[-2] == [cell.value for cell in sheet[1]]
        for x, value in enumerate(lines[-1], 1):
            sheet.cell(2, x, value)
        filled = io.BytesIO()
        book.save(filled)
        [row] = check(admin, to, filled.getvalue())["rows"]
        assert (row["state"], len(row["options"])) == ("NEW", 4)


def test_files_and_drafts_that_cannot_be_used(world: World, monkeypatch: Any) -> None:
    admin = world.admin()
    to, exam = draft(admin), survey(content(), code="exam", assessment_type="TEST")
    good = excel(HEAD, ["Да?", "да", "нет"])
    assert check(admin, to, b"not a file")["code"] == "file_unreadable"
    assert check(admin, to, b"x" * 2_000_001)["code"] == "file_too_large"
    assert check(admin, to, excel(HEAD))["code"] == "file_no_questions"
    assert check(admin, admin.post(SURVEYS, json=exam).json(), good)["code"] == "import_unavailable"
    assert check(admin, {"id": uuid4()}, good)["code"] == "not_found"
    monkeypatch.setattr(question_import, "MAX_QUESTIONS", 1)
    two = excel(HEAD, ["Да?", "да", "нет"], ["Нет?", "да", "нет"])
    assert check(admin, to, two)["code"] == "file_many_questions"
    admin.post(f"{SURVEYS}/{to['id']}/archive")
    assert check(admin, to, good)["code"] == "survey_archived"


def test_a_full_section_gets_a_new_one_after_it(world: World) -> None:
    admin = world.admin()
    to = draft(admin, *(question() for _ in range(199)))
    data = excel(HEAD, ["Один?", "да", "нет"], ["Два?", "да", "нет"])
    done = confirm(admin, to, data, check(admin, to, data)).json()["survey"]
    assert [len(s["questions"]) for s in done["content"]["sections"]] == [199, 2]


def test_only_administrators_import(world: World) -> None:
    admin, school = world.admin(), world.school()
    to = draft(admin)
    world.user("d@example.org", Role.SCHOOL_DIRECTOR, school)
    path = f"{SURVEYS}/{to['id']}/questions"
    params: dict[str, str | int] = {"digest": "x", "revision": 1}
    for client, status in ((world.login("d@example.org"), 403), (world.client(), 401)):
        assert client.get(f"{path}/template").status_code == status
        assert client.post(f"{path}/check", content=b"x", headers=FILE).status_code == status
        answer = client.post(f"{path}/import", content=b"x", headers=FILE, params=params)
        assert answer.status_code == status
