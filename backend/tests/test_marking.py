"""Scores and correct answers: kept with the survey, never shown to those who answer."""

from collections.abc import Iterator
from typing import Any

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.database import get_engine
from app.models.enums import AssessmentType, Role
from app.schemas.survey import Marking, SurveyContent, marking_problems
from tests.conftest import ALEMBIC
from tests.test_assignments import ADMIN, MINE, assign, publish
from tests.test_surveys import SURVEYS, Json, content, question, survey
from tests.world import API, World


def ids(item: Json) -> list[str]:
    return [option["id"] for option in item["options"]]


def fields(found: Any) -> Iterator[tuple[str, Any]]:
    """Every name with its value, however deep."""
    if isinstance(found, list):
        for item in found:
            yield from fields(item)
    if isinstance(found, dict):
        for name, value in found.items():
            yield name, value
            yield from fields(value)


def scores(item: Json) -> Json:
    return {"points": {id_: n for n, id_ in enumerate(ids(item))}}


def codes(type_: AssessmentType, body: Json, marking: Json) -> list[str]:
    found = marking_problems(
        type_, SurveyContent.model_validate(body), Marking.model_validate(marking)
    )
    return [problem.code for problem in found]


def test_a_survey_scores_all_options_of_a_question_or_none() -> None:
    item, plain = question("SINGLE_CHOICE", 4), question("DROPDOWN", 2)
    body = content(item, plain, question())
    assert codes(AssessmentType.SURVEY, body, {}) == []
    assert codes(AssessmentType.SURVEY, body, scores(item)) == []
    assert codes(AssessmentType.SURVEY, body, {"points": {ids(item)[0]: 0}}) == [
        "points_incomplete"
    ]


def test_a_test_needs_the_right_number_of_correct_answers() -> None:
    one, many = question("SINGLE_CHOICE", 4), question("MULTIPLE_CHOICE", 4)

    def check(item: Json, count: int) -> list[str]:
        return codes(AssessmentType.TEST, content(item), {"correct": ids(item)[:count]})

    assert [check(one, n) for n in (0, 1, 2)] == [["correct_missing"], [], ["correct_missing"]]
    assert [check(many, n) for n in (0, 1, 2, 4)] == [
        ["correct_missing"],
        ["correct_missing"],
        [],
        [],
    ]
    assert codes(AssessmentType.TEST, content(question()), {}) == ["not_a_choice"]


@pytest.mark.integration
def test_marking_must_fit_the_type_and_the_questions(world: World) -> None:
    admin = world.admin()
    one, many, other = (
        question(t, 3) for t in ("SINGLE_CHOICE", "MULTIPLE_CHOICE", "SINGLE_CHOICE")
    )
    body = content(one, many)
    refused: list[tuple[Json, str]] = [
        ({"marking": scores(other)}, "marking_invalid"),
        ({"marking": scores(many)}, "marking_invalid"),
        ({"marking": {"correct": ids(one)[:1]}}, "marking_invalid"),
        ({"marking": {"points": {ids(one)[0]: -1}}}, "validation_error"),
        ({"assessment_type": "TEST", "marking": scores(one)}, "marking_invalid"),
        ({"assessment_type": "TEST", "marking": {"correct": ids(other)}}, "marking_invalid"),
        ({"assessment_type": "TEST", "anonymity_mode": "ANONYMOUS"}, "test_anonymous"),
        ({"assessment_type": "EXAM"}, "validation_error"),
    ]
    for extra, code in refused:
        answer = admin.post(SURVEYS, json=survey(body, **extra))
        assert (answer.status_code, answer.json()["code"]) == (422, code), extra


@pytest.mark.integration
def test_marking_survives_edits_copies_and_is_frozen_when_published(world: World) -> None:
    admin = world.admin()
    item = question("SINGLE_CHOICE", 3)
    created = admin.post(SURVEYS, json=survey(content(item), marking=scores(item))).json()
    path = f"{SURVEYS}/{created['id']}"
    assert (created["assessment_type"], created["marking"]["points"]) == (
        "SURVEY",
        scores(item)["points"],
    )
    admin.post(f"{path}/publish", json={"revision": 1})

    # The editor does not know about scores yet: saving keeps those of the options that stay.
    gone = item["options"].pop()["id"]
    saved = admin.put(path, json=survey(content(item), revision=1)).json()
    assert saved["marking"]["points"] == scores(item)["points"]
    assert gone in admin.get(f"{path}/versions/1").json()["marking"]["points"]
    copied = admin.post(f"{path}/copy", json={"code": "copy"}).json()
    assert copied["marking"] == saved["marking"]

    with pytest.raises(DBAPIError, match="immutable"):
        world.session.execute(text("UPDATE survey_versions SET marking = '{}'"))
    world.session.rollback()


@pytest.mark.integration
def test_the_type_is_chosen_once_and_a_test_needs_its_answers(world: World) -> None:
    admin = world.admin()
    item = question("SINGLE_CHOICE", 2)
    created = admin.post(SURVEYS, json=survey(content(item), assessment_type="TEST")).json()
    path = f"{SURVEYS}/{created['id']}"
    refused = admin.post(f"{path}/publish", json={"revision": 1}).json()
    assert [problem["code"] for problem in refused["details"]] == ["correct_missing"]

    change = survey(content(item), revision=1, assessment_type="SURVEY")
    assert admin.put(path, json=change).status_code == 422
    anonymous = survey(content(item), revision=1, anonymity_mode="ANONYMOUS")
    assert admin.put(path, json=anonymous).json()["code"] == "test_anonymous"
    marked = survey(content(item), revision=1, marking={"correct": ids(item)[:1]})
    assert admin.put(path, json=marked).json()["assessment_type"] == "TEST"
    assert admin.post(f"{path}/publish", json={"revision": 2}).is_success
    assert admin.post(f"{path}/copy", json={"code": "c"}).json()["assessment_type"] == "TEST"
    with pytest.raises(DBAPIError, match="tests_have_names"):
        world.session.execute(text("UPDATE surveys SET anonymity_mode = 'ANONYMOUS'"))
    world.session.rollback()


@pytest.mark.integration
def test_nobody_who_answers_receives_the_marking(world: World) -> None:
    admin, school = world.admin(), world.school()
    world.user("t@example.org", Role.TEACHER, school)
    world.user("d@example.org", Role.SCHOOL_DIRECTOR, school)
    item, choice = question("SINGLE_CHOICE", 4), question("SINGLE_CHOICE", 4)
    cases: list[tuple[Json, Any]] = [
        (item, {"code": "exam", "assessment_type": "TEST", "marking": {"correct": ids(item)[:1]}}),
        (choice, {"code": "weighted", "marking": scores(choice)}),
    ]
    for asked, extra in cases:
        id_ = publish(admin, content(asked), **extra)
        given = assign(admin, id_, school_ids=[str(school.id)])
        teacher, director = world.login("t@example.org"), world.login("d@example.org")
        mine = f"{MINE}/{given['id']}"
        answers = {"attempt": 1, "answers": {asked["id"]: ids(asked)[1]}}
        seen = [
            teacher.get(MINE),
            teacher.get(mine),
            teacher.put(f"{mine}/draft", json=answers),
            teacher.get(mine),
            teacher.post(f"{mine}/submit", json=answers),
            teacher.get(mine),
            teacher.get(f"{mine}/responses/1"),
            teacher.get(f"{API}/notifications"),
            director.get(f"{API}/school/assignments"),
            director.get(f"{API}/school/assignments/{given['id']}"),
        ]
        for answer in seen:
            assert answer.is_success, answer.text
            if answer.status_code == 204:
                continue
            assert "marking" not in answer.text, answer.request.url
            # The test itself goes on until 2095, so only the score of the sent answer is shown.
            for word in ("correct", "points"):
                found = [value for key, value in fields(answer.json()) if key == word]
                assert set(found) <= ({0, None} if word == "points" else {None})
            if answer in seen[:5]:
                assert "points" not in answer.text, answer.request.url
        for client in (teacher, director):
            for path in ("", f"/{id_}", f"/{id_}/versions/1"):
                assert client.get(f"{SURVEYS}{path}").status_code == 403
            assert client.get(ADMIN, params={"survey_id": id_}).status_code == 403


@pytest.mark.integration
def test_existing_surveys_and_answers_are_kept_by_the_migration(empty_database: str) -> None:
    command.upgrade(ALEMBIC, "0021")
    add = """
        INSERT INTO surveys (id, code, kind, anonymity_mode, status, draft, revision, created_by)
        VALUES (gen_random_uuid(), 'old', 'PERIODIC', 'ANONYMOUS', 'PUBLISHED', '{"a": 1}', 1,
                gen_random_uuid());
        INSERT INTO survey_versions
            (id, survey_id, version_number, anonymity_mode, content, published_by)
        SELECT gen_random_uuid(), id, 1, anonymity_mode, draft, created_by FROM surveys;
    """
    with get_engine().begin() as connection:
        connection.execute(text(add))
    command.upgrade(ALEMBIC, "0022")
    query = text(
        "SELECT s.assessment_type, s.marking, s.draft, v.marking, v.content"
        " FROM surveys s JOIN survey_versions v ON v.survey_id = s.id"
    )
    with get_engine().begin() as connection:
        assert connection.execute(query).one() == ("SURVEY", {}, {"a": 1}, {}, {"a": 1})
        connection.execute(text("""UPDATE surveys SET marking = '{"points": {}}'"""))
    with pytest.raises(DBAPIError, match="would lose"):
        command.downgrade(ALEMBIC, "0021")
    with get_engine().begin() as connection:
        connection.execute(text("UPDATE surveys SET marking = '{}'"))
    command.downgrade(ALEMBIC, "0021")
    command.upgrade(ALEMBIC, "head")
