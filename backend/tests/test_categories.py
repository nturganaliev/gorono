import io
from typing import Any
from uuid import uuid4

import pytest
from alembic import command
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.database import get_engine
from app.models.enums import Role
from app.services import question_import
from tests.conftest import ALEMBIC
from tests.test_question_import import check, confirm
from tests.test_staff_import import excel
from tests.test_surveys import SURVEYS, Json, content, question, survey
from tests.world import API, World

pytestmark = pytest.mark.integration
CATEGORIES = f"{API}/admin/categories"
OPTIONS = ["Вариант A", "Вариант B", "Вариант C", "Вариант D"]
FIRST = [
    "Общий опрос",
    "Оценочный опрос",
    "Оценка учреждения",
    "Оценка педагога",
    "Отзывы учеников",
    "Свой опрос",
]


def body(**extra: Any) -> Json:
    """Tests share the categories, so each one has names of its own."""
    name = uuid4().hex
    return {"name_ru": f"К {name}", "name_ky": f"Т {name}"} | extra


def add(admin: TestClient, **extra: Any) -> Json:
    answer = admin.post(CATEGORIES, json=body(**extra))
    assert answer.status_code == 201, answer.text
    created: Json = answer.json()
    return created


def named(admin: TestClient, name: str) -> Json:
    found: Json = next(c for c in admin.get(CATEGORIES).json() if c["name_ru"] == name)
    return found


def draft(admin: TestClient, category: Json | None, languages: tuple[str, ...] = ("ru",)) -> Json:
    id_ = category and category["id"]
    data = survey(content(languages=languages), code=uuid4().hex[:8], category_id=id_)
    # As the page creates it: with one section and nothing in it.
    answer = admin.post(SURVEYS, json=data)
    assert answer.status_code == 201, answer.text
    created: Json = answer.json()
    return created


def problems(admin: TestClient, category: Json | None, *lines: list[Any]) -> list[Any]:
    return [r["problems"] for r in check(admin, draft(admin, category), excel(*lines))["rows"]]


def table(admin: TestClient, to: Json, locale: str = "ru") -> list[list[list[Any]]]:
    path = f"{SURVEYS}/{to['id']}/questions/template"
    book = load_workbook(io.BytesIO(admin.get(path, params={"locale": locale}).content))
    return [[list(row) for row in sheet.iter_rows(values_only=True)] for sheet in book.worksheets]


@pytest.mark.parametrize("name", FIRST)
def test_the_examples_of_every_table_can_be_loaded(world: World, name: str) -> None:
    admin = world.admin()
    category = named(admin, name)
    assert category["name_ky"] and category["description_ru"] and category["description_ky"]
    points = [0, 1, 2, 3] if category["template"]["points"] else []
    for languages in (("ru",), ("ru", "ky")):
        to = draft(admin, category, languages)
        for locale in ("ru", "ky"):
            [headings, *_], notes = table(admin, to, locale)
            width = len(headings)
            start = next(n for n, row in enumerate(notes) if row[:width] == headings)
            examples = [row[:width] for row in notes[start + 1 :]]
            rows = check(admin, to, excel(headings, *examples))["rows"]
            assert rows and all(row["problems"] == [] for row in rows)
            assert rows[0]["points"] == points


def test_a_category_has_the_columns_it_was_given(world: World) -> None:
    admin = world.admin()
    assert [c["name_ru"] for c in admin.get(CATEGORIES).json()][:6] == FIRST
    assert [table(admin, draft(admin, named(admin, name)))[0][0] for name in FIRST] == [
        ["Вопрос", *OPTIONS],
        ["Вопрос", *OPTIONS],
        ["Раздел", "Вопрос", *OPTIONS],
        ["Раздел", "Вопрос", *OPTIONS],
        ["Раздел", "Вопрос", *OPTIONS, "Обязательный"],
        [
            *("Раздел", "Вопрос", "Тип вопроса", *OPTIONS),
            *("Вариант E", "Вариант F", "Обязательный"),
        ],
    ]


def test_questions_go_to_the_sections_of_the_file(world: World) -> None:
    admin = world.admin()
    to = draft(admin, named(admin, "Отзывы учеников"))
    head = ["Раздел", "Вопрос", *OPTIONS[:2], "Обязательный"]
    data = excel(
        head,
        ["Уроки", "Понятно?", "да", "нет", None],
        ["Столовая", "Вкусно?", "да", "нет", "Нет"],
        ["уроки ", "Интересно?", "да", "нет", "да"],
        ["Столовая", "Понятно?", "да", "нет", None],  # not a repeat of the first
        ["Столовая", "Вкусно?", "нет", "да", None],
    )
    checked = check(admin, to, data)
    assert [r["state"] for r in checked["rows"]] == ["NEW", "NEW", "NEW", "NEW", "DUPLICATE"]
    assert [r["required"] for r in checked["rows"]] == [True, False, True, True, True]
    assert checked["rows"][1]["section"]["ru"] == "Столовая"
    done = confirm(admin, to, data, checked).json()["survey"]
    # The empty section of a new survey has become the first one.
    assert [
        (s["title"]["ru"], [(q["text"]["ru"], q["required"]) for q in s["questions"]])
        for s in done["content"]["sections"]
    ] == [
        ("Уроки", [("Понятно?", True), ("Интересно?", True)]),
        ("Столовая", [("Вкусно?", False), ("Понятно?", True)]),
    ]
    assert done["problems"] == [] and done["marking"]["points"] == {}

    data = excel(head, ["СТОЛОВАЯ", "Чисто?", "да", "нет", None])
    more = confirm(admin, to, data, check(admin, to, data)).json()["survey"]
    assert [len(s["questions"]) for s in more["content"]["sections"]] == [2, 3]


def test_a_section_that_is_full_goes_on_in_another(world: World) -> None:
    admin = world.admin()
    to = draft(admin, named(admin, "Оценка педагога"))
    size = question_import.MAX_QUESTIONS - 1
    for part in range(2):
        rows = [["Р", f"{part}-{n}?", "а", "б"] for n in range(size)]
        data = excel(["Раздел", "Вопрос", *OPTIONS[:2]], *rows)
        done = confirm(admin, to, data, check(admin, to, data)).json()["survey"]
    sections = done["content"]["sections"]
    assert [(s["title"]["ru"], len(s["questions"])) for s in sections] == [("Р", size)] * 2


def test_points_are_those_of_the_category(world: World) -> None:
    admin = world.admin()
    category = add(admin, template={"options": 3, "points": [10, 5, 0], "types": True})
    to = draft(admin, category)
    data = excel(
        ["Вопрос", "Тип вопроса", *OPTIONS[:3]],
        ["Один?", "single", "а", "б", "в"],
        ["Два?", None, "а", "б", None],
        ["Несколько?", "MULTIPLE", "а", "б", "в"],
        ["Почему?", "TEXT", None, None, None],
    )
    checked = check(admin, to, data)
    assert [(r["type"], r["points"]) for r in checked["rows"]] == [
        ("SINGLE_CHOICE", [10, 5, 0]),
        ("SINGLE_CHOICE", [10, 5]),
        ("MULTIPLE_CHOICE", []),
        ("LONG_TEXT", []),
    ]
    done = confirm(admin, to, data, checked).json()["survey"]
    assert sorted(done["marking"]["points"].values()) == [0, 5, 5, 10, 10]
    assert done["problems"] == []


def test_rows_are_checked_by_the_rules_of_the_category(world: World) -> None:
    admin = world.admin()
    assert problems(
        admin,
        named(admin, "Оценочный опрос"),
        ["Вопрос", *OPTIONS, "Вариант E"],
        ["Все?", 1, 2, 3, 4, None],
        ["Мало?", 1, 2, 3, None, None],
        ["Один?", 1, None, None, None, None],
        ["Много?", 1, 2, 3, 4, 5],
    ) == [[], ["options_not_all"], ["too_few_options"], ["options_too_many"]]
    assert problems(
        admin,
        named(admin, "Свой опрос"),
        ["Раздел", "Вопрос", "Тип вопроса", *OPTIONS[:2], "Обязательный"],
        [None, "Где?", "SINGLE", "а", "б", "да"],
        ["Р", "Какой?", "может быть", "а", "б", "да"],
        ["Р", "Нужен?", "SINGLE", "а", "б", "наверное"],
        ["Р", "Словами?", "TEXT", "а", None, "нет"],
    ) == [
        ["section_missing"],
        ["answer_type_unknown"],
        ["required_unknown"],
        ["text_has_options"],
    ]


def test_columns_the_category_does_not_have_are_not_lost_silently(world: World) -> None:
    admin = world.admin()
    lines: list[list[Any]] = [
        ["Раздел", "Вопрос", *OPTIONS[:2], "Правильные ответы"],
        ["Р", "Один?", "а", "б", None],
        [None, "Два?", "а", "б", None],
        [None, "Три?", "а", "б", "A"],
    ]
    for category in (None, named(admin, "Общий опрос")):
        assert problems(admin, category, *lines) == [["column_unused"], [], ["column_unused"]]
    # Without a column that the category needs, the whole file is refused.
    to = draft(admin, named(admin, "Оценка педагога"))
    assert check(admin, to, excel(["Вопрос", *OPTIONS], ["Как?", 1, 2]))["code"] == "file_columns"


def test_a_survey_without_a_category_is_loaded_as_before(world: World) -> None:
    admin = world.admin()
    to = draft(admin, None)
    assert table(admin, to)[0][0] == ["Вопрос", *OPTIONS]
    checked = check(admin, to, excel(["Вопрос", *OPTIONS, "Вариант E"], ["Как?", 1, 2, 3, 4, 5]))
    assert checked["rows"][0]["points"] == [0, 1, 2, 3, 4]


def test_changing_a_category_leaves_its_surveys_alone(world: World) -> None:
    admin = world.admin()
    category = add(admin, template={"options": 2, "points": [0, 1]})
    path = f"{CATEGORIES}/{category['id']}"
    to = draft(admin, category)
    place = f"{SURVEYS}/{to['id']}"
    head = ["Вопрос", *OPTIONS[:2]]
    data = excel(head, ["Как?", "а", "б"])
    done = confirm(admin, to, data, check(admin, to, data)).json()["survey"]
    data = excel(head, ["Ещё?", "а", "б"])
    checked = check(admin, to, data)

    changed = body(template={"options": 2, "points": [5, 0]}, is_active=False)
    assert admin.put(path, json=changed).status_code == 200
    now = admin.get(place).json()
    assert now["category"]["name_ru"] == changed["name_ru"]
    assert now | {"category": None} == done | {"category": None}
    # What was shown is not what would be added now.
    assert confirm(admin, to, data, checked).json()["code"] == "file_changed"

    # A survey keeps a category that is switched off, but no other survey can take it.
    def save(revision: int, **extra: Any) -> Any:
        settings = survey(now["content"], code=now["code"], revision=revision)
        return admin.put(place, json=settings | extra).json()["category"]

    revision = now["revision"]
    assert save(revision, category_id=category["id"])["id"] == category["id"]
    assert save(revision + 1)["id"] == category["id"]  # an old page does not know of it
    refused = admin.post(SURVEYS, json=survey(code="new", category_id=category["id"]))
    assert refused.json()["code"] == "category_inactive"
    copied = admin.post(f"{place}/copy", json={"code": "copy"}).json()
    assert copied["category"]["id"] == category["id"]
    assert save(revision + 2, category_id=None) is None


def test_only_an_unused_category_can_be_deleted(world: World) -> None:
    admin = world.admin()
    category = add(admin)
    path = f"{CATEGORIES}/{category['id']}"
    to = draft(admin, category)
    assert named(admin, category["name_ru"])["survey_count"] == 1
    assert admin.delete(path).json()["code"] == "category_used"
    assert admin.delete(f"{SURVEYS}/{to['id']}").status_code == 204
    assert admin.delete(path).status_code == 204
    assert admin.put(path, json=body()).status_code == 404
    unknown = admin.post(SURVEYS, json=survey(category_id=category["id"]))
    assert unknown.json()["code"] == "category_unknown"
    actions = [e.action for e in world.audit() if e.action.startswith("category.")]
    assert sorted(actions) == ["category.created", "category.deleted"]


def test_names_do_not_repeat_and_rules_must_make_sense(world: World) -> None:
    admin = world.admin()
    again = body(name_ru=add(admin)["name_ru"])
    assert admin.post(CATEGORIES, json=again).json()["code"] == "category_name_taken"
    for template in ({"options": 1}, {"options": 11}, {"options": 3, "points": [0, 1]}):
        assert admin.post(CATEGORIES, json=body(template=template)).status_code == 422
    assert admin.post(CATEGORIES, json=body(name_ky=" ")).status_code == 422


def test_a_test_has_no_category(world: World) -> None:
    admin = world.admin()
    data = survey(content(question("SINGLE_CHOICE", 2)), assessment_type="TEST")
    refused = admin.post(SURVEYS, json=data | {"category_id": named(admin, FIRST[0])["id"]})
    assert refused.json()["code"] == "test_category"
    assert admin.post(SURVEYS, json=data).json()["category"] is None


@pytest.mark.parametrize("role", [Role.SCHOOL_DIRECTOR, Role.TEACHER])
def test_only_administrators_have_categories(world: World, role: Role) -> None:
    path = f"{CATEGORIES}/{named(world.admin(), FIRST[0])['id']}"
    world.user("p@example.org", role, world.school())
    person = world.login("p@example.org")
    assert person.get(CATEGORIES).status_code == 403
    assert person.post(CATEGORIES, json=body()).status_code == 403
    assert person.put(path, json=body()).status_code == 403
    assert person.delete(path).status_code == 403


def test_the_migration_keeps_surveys_and_does_not_lose_categories(empty_database: str) -> None:
    command.upgrade(ALEMBIC, "0024")
    add_survey = """
        INSERT INTO surveys (id, code, kind, anonymity_mode, status, draft, revision, created_by)
        VALUES (gen_random_uuid(), 'old', 'PERIODIC', 'ANONYMOUS', 'DRAFT', '{"a": 1}', 1,
                gen_random_uuid())
    """
    with get_engine().begin() as connection:
        connection.execute(text(add_survey))
    command.upgrade(ALEMBIC, "0025")
    with get_engine().begin() as connection:
        found = connection.execute(text("SELECT draft, category_id FROM surveys")).one()
        assert found == ({"a": 1}, None)
        choose = "UPDATE surveys SET category_id = (SELECT id FROM survey_categories LIMIT 1)"
        connection.execute(text(choose))
    with pytest.raises(DBAPIError, match="would lose"):
        command.downgrade(ALEMBIC, "0024")
    with get_engine().begin() as connection:
        connection.execute(text("UPDATE surveys SET category_id = NULL"))
    command.downgrade(ALEMBIC, "0024")
    command.upgrade(ALEMBIC, "head")
