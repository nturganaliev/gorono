"""Knowledge tests: evaluation, when scores and correct answers are shown, results and Excel."""

import io
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import update

from app.core.security import now
from app.models import SurveyAssignment
from app.models.enums import Role
from app.schemas.survey import Marking, SurveyContent
from app.services.scoring import TestScoring
from tests.test_assignments import ADMIN, MINE, assign, publish
from tests.test_marking import ids, scores
from tests.test_question_import import check, confirm
from tests.test_results import RESULTS, close, export, get, rows, submit, teachers
from tests.test_staff_import import excel
from tests.test_surveys import SURVEYS, Json, content, question, survey
from tests.world import World

HEAD = ["Вопрос", "Тип вопроса", "Вариант A", "Вариант B", "Вариант C", "Правильные ответы"]


def pair() -> tuple[Json, Json, Json]:
    """One question with one correct answer (B), one with two (A, C), and the marking."""
    one, many = question("SINGLE_CHOICE", 4), question("MULTIPLE_CHOICE", 4)
    return one, many, {"correct": [ids(one)[1], ids(many)[0], ids(many)[2]]}


def scoring(body: Json, marking: Json) -> TestScoring:
    return TestScoring(SurveyContent.model_validate(body), Marking.model_validate(marking))


def exam(admin: TestClient, body: Json, marking: Json, **extra: Any) -> str:
    return publish(admin, body, assessment_type="TEST", marking=marking, **extra)


def finish(world: World, assignment: Json, minutes: int) -> None:
    """The end was this many minutes ago."""
    end = now() - timedelta(minutes=minutes)
    world.session.execute(
        update(SurveyAssignment)
        .where(SurveyAssignment.id == assignment["id"])
        .values(opens_at=end - timedelta(days=1), due_at=end)
    )
    world.session.commit()


def test_only_exactly_the_correct_options_earn_the_point() -> None:
    one, many, marking = pair()
    found = scoring(content(one, many), marking)
    a, b, c, d = ids(many)

    def points(answers: Json) -> tuple[float, int, float | None]:
        score = found.of(answers)
        return score.points, score.maximum, score.percent

    right = {one["id"]: ids(one)[1]}
    assert points(right | {many["id"]: [c, a]}) == (2, 2, 100.0)
    for chosen in ([a], [a, b], [a, b, c], [a, b, c, d], [b, d]):
        assert points(right | {many["id"]: chosen}) == (1, 2, 50.0), chosen
    assert points({one["id"]: ids(one)[0], many["id"]: [a, c]}) == (1, 2, 50.0)
    assert points({}) == (0, 2, 0.0)  # what is left out still counts

    one["options"].reverse()
    many["options"].reverse()
    assert scoring(content(one, many), marking).of(right | {many["id"]: [a, c]}).points == 2


def test_partial_credit_takes_wrong_choices_away() -> None:
    many = question("MULTIPLE_CHOICE", 5)
    a, b, c, d, e = ids(many)
    found = scoring(content(many), {"correct": [a, b, c], "partial_credit": True})
    expected = [([a, b, c], 1), ([a, b], 0.67), ([a, b, d], 0.33), ([a, d], 0), ([d, e], 0)]
    for chosen, points in expected:
        assert found.of({many["id"]: chosen}).points == points, chosen
    assert found.of({many["id"]: [a, b, c, d, e]}).points == 0.33  # choosing all does not pay
    single = question("SINGLE_CHOICE", 2)
    assert (
        scoring(content(single), {"correct": ids(single)[:1], "partial_credit": True})
        .of({single["id"]: ids(single)[1]})
        .points
        == 0
    )


@pytest.mark.integration
def test_settings_of_a_test_do_not_fit_a_survey(world: World) -> None:
    admin = world.admin()
    one, many, marking = pair()
    for extra in ({"partial_credit": True}, {"review": "NEVER"}):
        refused = admin.post(SURVEYS, json=survey(content(one), marking=scores(one) | extra))
        assert refused.json()["code"] == "marking_invalid"
    body = survey(
        content(one, many),
        assessment_type="TEST",
        marking=marking | {"partial_credit": True, "review": "NEVER"},
    )
    created = admin.post(SURVEYS, json=body).json()
    saved = admin.put(
        f"{SURVEYS}/{created['id']}", json=survey(content(one, many), revision=1)
    ).json()
    assert (saved["marking"]["partial_credit"], saved["marking"]["review"]) == (True, "NEVER")


@pytest.mark.integration
def test_correct_answers_wait_until_nobody_can_take_the_test(world: World) -> None:
    admin, school = world.admin(), world.school()
    teachers(world, school, "t1", "t2")
    one, many, marking = pair()
    id_ = exam(admin, content(one, many), marking)
    given = assign(admin, id_, roles=["TEACHER"])
    later = assign(admin, id_, roles=["TEACHER"])  # the same test for another group
    submit(world, "t1", given, {one["id"]: ids(one)[1], many["id"]: [ids(many)[0]]})

    def seen(name: str = "t1") -> tuple[Json, Json]:
        client = world.login(f"{name}@example.org")
        path = f"{MINE}/{given['id']}"
        return client.get(path).json(), client.get(f"{path}/responses/1").json()

    page, answer = seen()
    assert (page["assessment_type"], page["review"]) == ("TEST", "LATER")
    assert page["responses"][0]["score"] == {"points": 1, "maximum": 2, "percent": 50.0}
    assert (answer["score"]["points"], answer["correct"]) == (1, None)

    finish(world, given, 3)  # somebody may still be sending the last answer
    assert seen()[1]["correct"] is None
    finish(world, given, 6)
    assert (seen()[0]["review"], seen()[1]["correct"]) == ("LATER", None)  # the other group
    close(admin, later)
    page, answer = seen()
    assert page["review"] == "OPEN"
    assert sorted(answer["correct"]) == sorted(marking["correct"])
    assert world.login("t2@example.org").get(f"{MINE}/{given['id']}/responses/1").status_code == 404

    # Now that the answers are known, the test does not start again.
    body = {"status": "ACTIVE", "due_at": "2095-01-01T00:00:00Z"}
    assert admin.put(f"{ADMIN}/{given['id']}", json=body).json()["code"] == "test_over"


@pytest.mark.integration
def test_the_review_can_be_switched_off(world: World) -> None:
    admin = world.admin()
    teachers(world, world.school(), "t1")
    one, _, _ = pair()
    id_ = exam(admin, content(one), {"correct": ids(one)[:1], "review": "NEVER"})
    given = assign(admin, id_, roles=["TEACHER"])
    submit(world, "t1", given, {one["id"]: ids(one)[0]})
    close(admin, given)
    client = world.login("t1@example.org")
    assert client.get(f"{MINE}/{given['id']}").json()["review"] == "NEVER"
    answer = client.get(f"{MINE}/{given['id']}/responses/1").json()
    assert (answer["score"]["percent"], answer["correct"]) == (100.0, None)


@pytest.mark.integration
def test_the_best_attempt_counts_and_scores_wait_for_the_last_one(world: World) -> None:
    admin = world.admin(answers=True)
    teachers(world, world.school(), "t1", "t2")
    one, many, marking = pair()
    many["required"] = False
    given = assign(
        admin, exam(admin, content(one, many), marking), roles=["TEACHER"], max_attempts=3
    )
    right, wrong = {one["id"]: ids(one)[1]}, {one["id"]: ids(one)[0]}
    submit(world, "t1", given, right)
    submit(world, "t1", given, wrong, 2)
    client = world.login("t1@example.org")
    page = client.get(f"{MINE}/{given['id']}").json()
    # Comparing the scores of two attempts would tell which answer is correct.
    assert [response["score"] for response in page["responses"]] == [None, None]
    assert client.get(f"{MINE}/{given['id']}/responses/1").json()["score"] is None
    submit(world, "t1", given, wrong, 3)
    page = client.get(f"{MINE}/{given['id']}").json()
    assert [response["score"]["points"] for response in page["responses"]] == [1, 0, 0]
    submit(world, "t2", given, right | {many["id"]: [ids(many)[0], ids(many)[2]]})

    found = get(admin, given)
    assert (found["assessment_type"], found["responses"]) == ("TEST", 2)
    assert found["average"] == {"responses": 2, "points": 1.5, "maximum": 2.0, "percent": 75.0}
    first, second = found["questions"]
    assert (first["right"], second["right"]) == (
        {"answered": 2, "count": 2},
        {"answered": 2, "count": 1},
    )
    assert second["average_points"] == 0.5
    assert [option["correct"] for option in first["options"]] == [False, True, False, False]
    assert first["leading"] == [ids(one)[1]]
    [district] = found["districts"] or [{"shares": {first["id"]: first["right"]}}]
    assert district["shares"][first["id"]] == {"answered": 2, "count": 2}

    listed = admin.get(f"{RESULTS}/{given['id']}/answers").json()["items"]
    assert sorted((row["attempt_number"], row["counted"]) for row in listed) == [
        (1, True),
        (1, True),
        (2, False),
        (3, False),
    ]
    person = admin.get(f"{RESULTS}/{given['id']}/answers/{listed[0]['id']}").json()
    assert sorted(person["correct"]) == sorted(marking["correct"])

    table = rows(export(admin, given, "answers", "csv").content)
    assert table[0][-4:] == ["Баллы", "Максимум", "Результат, %", "Засчитан"]
    assert [row[-4:] for row in table[1:3]] == [["1", "2", "50,0", "Да"], ["0", "2", "0,0", ""]]
    table = rows(export(admin, given, "summary", "csv").content)
    assert table[0][5:] == ["Правильный ответ", "Средний балл", "Максимум"]
    assert [row[5:] for row in table[1:3]] == [["", "1,0", "1"], ["Да", "1,0", "1"]]


@pytest.mark.integration
def test_schools_and_other_administrators_do_not_see_scores(world: World) -> None:
    admin, plain, school = world.admin(answers=True), world.admin("p@example.org"), world.school()
    teachers(world, school, "t1")
    world.user("d@example.org", Role.SCHOOL_DIRECTOR, school)
    one, _, _ = pair()
    given = assign(admin, exam(admin, content(one), {"correct": ids(one)[:1]}), roles=["TEACHER"])
    submit(world, "t1", given, {one["id"]: ids(one)[0]})
    close(admin, given)
    assert get(plain, given)["hidden"] == "TOO_FEW"
    assert plain.get(f"{RESULTS}/{given['id']}/answers").status_code == 403
    director = world.login("d@example.org")
    assert director.get(f"{RESULTS}/{given['id']}/answers").status_code == 403
    assert director.get(f"{MINE}/{given['id']}/responses/1").status_code == 404
    seen = director.get(f"/api/v1/school/assignments/{given['id']}")
    assert seen.is_success
    assert "score" not in seen.text


@pytest.mark.integration
def test_a_test_is_filled_from_excel(world: World) -> None:
    admin, title = world.admin(), {"ru": "Тест", "ky": ""}
    body = {"languages": ["ru"], "title": title, "sections": []}
    to = admin.post(SURVEYS, json=survey(body, assessment_type="TEST")).json()
    data = excel(
        HEAD,
        ["2 + 2?", "SINGLE", 3, 4, 5, "B"],
        ["Чётные?", "несколько", 2, 3, 4, "c; A"],
    )
    checked = check(admin, to, data)
    assert [(r["type"], r["correct"], r["points"], r["state"]) for r in checked["rows"]] == [
        ("SINGLE_CHOICE", [1], [], "NEW"),
        ("MULTIPLE_CHOICE", [0, 2], [], "NEW"),
    ]
    done = confirm(admin, to, data, checked).json()["survey"]
    assert done["problems"] == []
    options = {
        option["id"]: option["text"]["ru"]
        for item in done["content"]["sections"][0]["questions"]
        for option in item["options"]
    }
    assert sorted(options[id_] for id_ in done["marking"]["correct"]) == ["2", "4", "4"]

    assert {r["state"] for r in check(admin, to, data)["rows"]} == {"DUPLICATE"}
    # The same question with another answer is neither skipped quietly nor added twice.
    [other] = check(admin, to, excel(HEAD, ["2 + 2?", "SINGLE", 3, 4, 5, "C"]))["rows"]
    assert (other["state"], other["problems"]) == ("INVALID", ["answer_differs"])


@pytest.mark.integration
def test_mistakes_in_the_answers_are_named(world: World) -> None:
    admin = world.admin()
    body = content(languages=("ru",))
    to = admin.post(SURVEYS, json=survey(body, assessment_type="TEST")).json()
    cases = [
        ("SINGLE", "A,B", "correct_missing"),
        ("SINGLE", None, "correct_missing"),
        ("MULTIPLE", "A", "correct_missing"),
        ("EXAM", "A", "type_unknown"),
        (None, "A", "type_unknown"),
        ("SINGLE", "D", "letters_empty"),
        ("SINGLE", "K", "letters_unknown"),
        ("SINGLE", "1", "letters_unknown"),
        ("MULTIPLE", "A,A", "letters_unknown"),
        ("SINGLE", "В", "letters_cyrillic"),  # the Russian letter
        ("SINGLE", "=CHAR(66)", "formula"),
    ]
    lines = [[f"Вопрос {n}", t, "а", "б", "в", key] for n, (t, key, _) in enumerate(cases)]
    data = excel(HEAD, *lines)
    checked = check(admin, to, data)
    for row, (_, _, code) in zip(checked["rows"], cases, strict=True):
        assert code in row["problems"], row
        assert row["state"] == "INVALID"
    assert [row["number"] for row in checked["rows"]] == list(range(2, len(cases) + 2))
    assert confirm(admin, to, data, checked).json()["code"] == "import_invalid"
    no_key = excel(HEAD[:-1], ["Вопрос", "SINGLE", "а", "б", "в"])
    assert check(admin, to, no_key)["code"] == "file_columns"


@pytest.mark.integration
@pytest.mark.parametrize("languages", [("ru",), ("ru", "ky")])
def test_the_template_of_a_test_can_be_loaded(world: World, languages: tuple[str, ...]) -> None:
    admin = world.admin()
    body = content(languages=languages)
    to = admin.post(SURVEYS, json=survey(body, assessment_type="TEST")).json()
    for locale in ("ru", "ky"):
        path = f"{SURVEYS}/{to['id']}/questions/template"
        book = load_workbook(io.BytesIO(admin.get(path, params={"locale": locale}).content))
        head = [cell.value for cell in book.worksheets[0][1]]
        assert len(head) == 5 * len(languages) + 2
        lines = [[cell.value for cell in row] for row in book.worksheets[1].iter_rows()]
        place = lines.index(head)
        examples = excel(head, *lines[place + 1 :])
        found = check(admin, to, examples)["rows"]
        assert [(row["correct"], row["problems"]) for row in found] == [([1], []), ([0, 2], [])]
