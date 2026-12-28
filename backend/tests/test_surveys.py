from copy import deepcopy
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.schemas.survey import SurveyContent, problems
from tests.world import API, World

SURVEYS = f"{API}/admin/surveys"
Json = dict[str, Any]


def line(value: str) -> Json:
    return {"ru": f"{value} ru", "ky": f"{value} ky"}


def question(type_: str = "SHORT_TEXT", options: int = 0) -> Json:
    return {
        "id": str(uuid4()),
        "type": type_,
        "text": line("Вопрос"),
        "options": [{"id": str(uuid4()), "text": line(f"Вариант {n}")} for n in range(options)],
    }


def content(*questions: Json, languages: tuple[str, ...] = ("ru", "ky")) -> Json:
    return {
        "languages": list(languages),
        "title": line("Опрос"),
        "sections": [{"id": str(uuid4()), "questions": list(questions)}],
    }


def survey(body: Json | None = None, **extra: Any) -> Json:
    return {
        "code": "directors",
        "kind": "PERIODIC",
        "anonymity_mode": "IDENTIFIED",
        "content": body or content(question()),
    } | extra


def codes(body: Json) -> list[str]:
    return [problem.code for problem in problems(SurveyContent.model_validate(body))]


def test_every_question_type_can_be_published() -> None:
    choices = [question(t, 2) for t in ("SINGLE_CHOICE", "DROPDOWN", "MULTIPLE_CHOICE")]
    assert codes(content(question(), question("LONG_TEXT"), *choices)) == []


def test_only_the_chosen_languages_are_required() -> None:
    body = content(question("DROPDOWN", 2), languages=("ky",))
    body["title"]["ru"] = body["sections"][0]["questions"][0]["text"]["ru"] = ""
    assert codes(body) == []
    assert codes(body | {"languages": ["ru", "ky"]}) == ["title_missing", "question_text_missing"]


def test_problems_point_at_the_question() -> None:
    one_option, blank, same = (question("SINGLE_CHOICE", n) for n in (1, 2, 2))
    blank["options"][0]["text"]["ky"] = "  "
    same["options"][1]["text"]["ky"] = same["options"][0]["text"]["ky"].upper()
    half_hint = question() | {"hint": {"ru": "Подсказка"}}
    found = problems(SurveyContent.model_validate(content(one_option, blank, same, half_hint)))
    assert [(p.code, str(p.question_id)) for p in found] == [
        ("too_few_options", one_option["id"]),
        ("option_text_missing", blank["id"]),
        ("options_repeat", same["id"]),
        ("question_text_missing", half_hint["id"]),
    ]


def test_section_without_questions_must_say_something() -> None:
    body = content(question())
    body["sections"].append({"id": str(uuid4())})
    assert codes(body) == ["section_empty"]
    body["sections"][1]["description"] = line("Вступайте в группу")
    assert codes(body) == []
    assert codes(content()) == ["no_questions", "section_empty"]


@pytest.mark.integration
def test_drafts_reject_malformed_content(world: World) -> None:
    admin = world.admin()
    repeated = question()
    for body in (
        content(question("GRID")),
        content(question("SHORT_TEXT", 2)),
        content(repeated, repeated),
        content(question(), languages=()),
        content(question(), languages=("ru", "ru")),
        content(question(), languages=("en",)),
        content(question()) | {"unknown": 1},
        content(question() | {"text": {"ru": "a\x00b"}}),
        content(question() | {"text": {"ru": "x" * 1001}}),
    ):
        assert admin.post(SURVEYS, json=survey(body)).status_code == 422
    # Unfinished is fine: an editor must be able to save halfway.
    assert admin.post(SURVEYS, json=survey(content(question("DROPDOWN")))).status_code == 201


@pytest.mark.integration
def test_published_version_survives_later_edits(world: World) -> None:
    admin = world.admin()
    first = survey(anonymity_mode="ANONYMOUS")
    created = admin.post(SURVEYS, json=first).json()
    path = f"{SURVEYS}/{created['id']}"
    assert (created["status"], created["has_unpublished_changes"]) == ("DRAFT", True)

    published = admin.post(f"{path}/publish", json={"revision": 1}).json()
    assert (published["status"], published["has_unpublished_changes"]) == ("PUBLISHED", False)
    again = admin.post(f"{path}/publish", json={"revision": 1})
    assert again.json()["code"] == "nothing_to_publish"

    second = deepcopy(first)
    second["anonymity_mode"] = "IDENTIFIED"
    second["content"]["title"]["ru"] = "Новое название"
    changed = admin.put(path, json=second | {"revision": 1}).json()
    assert (changed["revision"], changed["has_unpublished_changes"]) == (2, True)
    published = admin.post(f"{path}/publish", json={"revision": 2}).json()
    assert [v["version_number"] for v in published["versions"]] == [2, 1]

    one, two = (admin.get(f"{path}/versions/{n}").json() for n in (1, 2))
    assert one["content"]["title"]["ru"] == "Опрос ru"
    assert one["anonymity_mode"] == "ANONYMOUS"
    assert two["content"]["title"]["ru"] == "Новое название"
    assert admin.get(f"{path}/versions/3").status_code == 404
    assert [e.action for e in world.audit()] == [
        "survey.created",
        "survey.published",
        "survey.updated",
        "survey.published",
    ]


@pytest.mark.integration
@pytest.mark.parametrize(
    "statement", ["UPDATE survey_versions SET content = '{}'", "DELETE FROM survey_versions"]
)
def test_database_refuses_to_change_a_version(world: World, statement: str) -> None:
    admin = world.admin()
    created = admin.post(SURVEYS, json=survey()).json()
    admin.post(f"{SURVEYS}/{created['id']}/publish", json={"revision": 1})
    with pytest.raises(DBAPIError, match="immutable"):
        world.session.execute(text(statement))
    world.session.rollback()


@pytest.mark.integration
def test_incomplete_survey_is_not_published(world: World) -> None:
    admin, broken = world.admin(), question("SINGLE_CHOICE", 1)
    created = admin.post(SURVEYS, json=survey(content(broken))).json()
    response = admin.post(f"{SURVEYS}/{created['id']}/publish", json={"revision": 1})
    assert (response.status_code, response.json()["code"]) == (422, "survey_incomplete")
    assert response.json()["details"][0]["question_id"] == broken["id"]
    assert admin.get(f"{SURVEYS}/{created['id']}").json()["versions"] == []


@pytest.mark.integration
def test_second_editor_cannot_overwrite_the_first(world: World) -> None:
    admin = world.admin()
    path = f"{SURVEYS}/{admin.post(SURVEYS, json=survey()).json()['id']}"
    assert admin.put(path, json=survey(revision=1)).status_code == 200
    late = admin.put(path, json=survey(revision=1))
    assert (late.status_code, late.json()["code"]) == (409, "edit_conflict")
    # Publishing something the editor has not seen is refused too.
    assert admin.post(f"{path}/publish", json={"revision": 1}).json()["code"] == "edit_conflict"


@pytest.mark.integration
def test_archive_and_restore(world: World) -> None:
    admin = world.admin()
    path = f"{SURVEYS}/{admin.post(SURVEYS, json=survey()).json()['id']}"
    assert admin.post(SURVEYS, json=survey()).json()["code"] == "survey_code_taken"
    assert admin.post(f"{path}/archive").json()["status"] == "ARCHIVED"
    assert admin.put(path, json=survey(revision=1)).json()["code"] == "survey_archived"
    assert admin.post(f"{path}/publish", json={"revision": 1}).json()["code"] == "survey_archived"
    assert admin.post(f"{path}/restore").json()["status"] == "DRAFT"
    admin.post(f"{path}/publish", json={"revision": 1})
    admin.post(f"{path}/archive")
    assert admin.post(f"{path}/restore").json()["status"] == "PUBLISHED"
    assert admin.delete(path).status_code == 409  # published: archive only
    listed = admin.get(SURVEYS).json()
    assert [(s["title"]["ky"], s["versions"][0]["version_number"]) for s in listed] == [
        ("Опрос ky", 1)
    ]
    events = admin.get(f"{API}/admin/audit-events").json()["items"]
    assert events[0]["subject_name_ky"] == "Опрос ky"


@pytest.mark.integration
def test_a_copy_is_an_independent_draft(world: World) -> None:
    admin = world.admin()
    source = admin.post(SURVEYS, json=survey(content(question()), code="spring")).json()
    path = f"{SURVEYS}/{source['id']}"
    admin.post(f"{path}/publish", json={"revision": source["revision"]})

    assert admin.post(f"{path}/copy", json={"code": "spring"}).json()["code"] == "survey_code_taken"
    answer = admin.post(f"{path}/copy", json={"code": "autumn"})
    assert answer.status_code == 201
    copied = answer.json()
    assert (copied["status"], copied["versions"]) == ("DRAFT", [])
    assert (copied["content"], copied["kind"]) == (source["content"], source["kind"])

    data = survey(content(question()), code="autumn", revision=copied["revision"])
    assert admin.put(f"{SURVEYS}/{copied['id']}", json=data).status_code == 200
    assert admin.get(path).json()["content"] == source["content"]
    assert admin.post(f"{SURVEYS}/{uuid4()}/copy", json={"code": "x"}).status_code == 404


@pytest.mark.integration
def test_only_a_survey_never_published_can_be_deleted(world: World) -> None:
    admin = world.admin()
    draft = admin.post(SURVEYS, json=survey(code="draft")).json()
    path = f"{SURVEYS}/{draft['id']}"
    assert admin.delete(path).status_code == 204
    assert admin.get(path).status_code == 404
    assert admin.delete(path).status_code == 404
    event = world.audit()[-1]
    assert (event.action, event.details) == ("survey.deleted", {"code": "draft"})
    assert admin.post(SURVEYS, json=survey(code="draft")).status_code == 201  # the code is free

    kept = admin.post(SURVEYS, json=survey(code="kept")).json()
    path = f"{SURVEYS}/{kept['id']}"
    admin.post(f"{path}/publish", json={"revision": 1})
    admin.post(f"{path}/archive")
    answer = admin.delete(path)
    assert (answer.status_code, answer.json()["code"]) == (409, "survey_published")
    assert admin.get(path).status_code == 200
