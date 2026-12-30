"""What the columns of a question table mean. One format for each type of assessment.

`services/question_import.py` does everything that does not depend on the type.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol
from uuid import uuid4

from app.models.enums import AssessmentType, Locale
from app.schemas.survey import (
    Line,
    Marking,
    Option,
    Question,
    QuestionType,
    RowProblem,
    Section,
    SurveyContent,
    problems,
)
from app.services.spreadsheet import Row

MAX_TEXT = 1000


@dataclass
class Parsed:
    number: int
    text: Line
    options: list[Line]
    problems: list[RowProblem]
    question: Question | None = None  # only without problems
    marking: Marking = field(default_factory=Marking)


class QuestionFormat(Protocol):
    def columns(self, languages: Sequence[Locale]) -> dict[str, list[str]]:
        """A name for each column, and the headings it may have."""
        ...

    def required(self, languages: Sequence[Locale]) -> set[str]: ...

    def parse(self, row: Row, languages: Sequence[Locale], *, with_points: bool) -> Parsed: ...

    def template(
        self, languages: Sequence[Locale], locale: Locale
    ) -> tuple[list[str], list[list[str]]]:
        """The headings, and the lines that explain them."""
        ...


LETTERS = "ABCDEFGHIJ"
IN_TEMPLATE = 4
QUESTION = {Locale.ru: "Вопрос", Locale.ky: "Суроо"}
OPTION = {Locale.ru: "Вариант", Locale.ky: "Вариант"}
HELP = {
    Locale.ru: [
        ["Одна строка — один вопрос с одним ответом."],
        ["Нужны хотя бы два варианта. Заполняйте их по порядку, без пропусков."],
        ["Вариантов может быть до десяти: добавьте столбцы «Вариант E», «Вариант F» и дальше."],
        ["Баллы сайт ставит сам: A — 0, B — 1, C — 2, D — 3. Это можно выключить при загрузке."],
        ["Не используйте формулы. До 200 вопросов в одном файле."],
        [],
        ["Пример (этот лист не загружается):"],
    ],
    Locale.ky: [
        ["Бир сап — бир жообу бар бир суроо."],
        ["Жок дегенде эки вариант керек. Аларды ирети менен, калтырбай толтуруңуз."],
        [
            "Варианттар онго чейин болушу мүмкүн: «Вариант E», «Вариант F» жана андан ары"
            " тилкелерин кошуңуз."
        ],
        ["Упайларды сайт өзү коёт: A — 0, B — 1, C — 2, D — 3. Жүктөөдө муну өчүрсө болот."],
        ["Формулаларды колдонбоңуз. Бир файлда 200гө чейин суроо."],
        [],
        ["Үлгү (бул барак жүктөлбөйт):"],
    ],
}
EXAMPLE = {
    Locale.ru: ["Как часто вы читаете?", "Никогда", "Редко", "Часто", "Каждый день"],
    Locale.ky: ["Канчалык көп окуйсуз?", "Эч качан", "Сейрек", "Көп", "Күн сайын"],
}


class SurveyQuestions:
    """Question, Option A, Option B...: one answer is chosen from the list."""

    @staticmethod
    def _suffix(language: Locale, languages: Sequence[Locale]) -> str:
        return f" ({language.upper()})" if len(languages) > 1 else ""

    def columns(self, languages: Sequence[Locale]) -> dict[str, list[str]]:
        found = {}
        for language in languages:
            suffix = self._suffix(language, languages)
            questions = {"Question", *QUESTION.values()}
            found[f"question_{language}"] = [f"{word}{suffix}" for word in questions]
            for letter in LETTERS:
                words = {"Option", *OPTION.values()}
                found[f"{letter}_{language}"] = [f"{word} {letter}{suffix}" for word in words]
        return found

    def required(self, languages: Sequence[Locale]) -> set[str]:
        return {f"{name}_{language}" for language in languages for name in ("question", "A", "B")}

    def template(
        self, languages: Sequence[Locale], locale: Locale
    ) -> tuple[list[str], list[list[str]]]:
        letters = LETTERS[:IN_TEMPLATE]
        # Both languages of one text stand together.
        headings = [QUESTION[locale] + self._suffix(one, languages) for one in languages]
        for letter in letters:
            headings += [
                f"{OPTION[locale]} {letter}{self._suffix(one, languages)}" for one in languages
            ]
        # One text after another, each in all languages: the order of the headings.
        texts = zip(*(EXAMPLE[one] for one in languages), strict=True)
        example = [text for both in texts for text in both]
        return headings, [*HELP[locale], headings, example]

    def parse(self, row: Row, languages: Sequence[Locale], *, with_points: bool) -> Parsed:
        def line(name: str) -> dict[str, str]:
            return {
                one: row.cells[f"{name}_{one}"].text if f"{name}_{one}" in row.cells else ""
                for one in languages
            }

        texts = [line(letter) for letter in LETTERS]
        filled = [index for index, text in enumerate(texts) if any(text.values())]
        lines = [line("question"), *(texts[index] for index in filled)]
        found: list[RowProblem] = []
        if any(cell.is_formula for cell in row.cells.values()):
            found.append("formula")
        if any(cell.is_date for cell in row.cells.values()):
            found.append("date")
        if filled != list(range(len(filled))):
            found.append("option_gap")
        if any(len(text) > MAX_TEXT for one in lines for text in one.values()):
            found.append("too_long")
        shown = [
            Line.model_validate({k: text[:MAX_TEXT] for k, text in one.items()}) for one in lines
        ]
        question = Question(
            id=uuid4(),
            type=QuestionType.SINGLE_CHOICE,
            text=shown[0],
            options=[Option(id=uuid4(), text=text) for text in shown[1:]],
        )
        found += question_problems(question, languages)
        if found:
            return Parsed(row.number, shown[0], shown[1:], found)
        # A is 0, B is 1 and so on. Kept by the id of the option, whatever its place later.
        points = {option.id: n for n, option in enumerate(question.options)} if with_points else {}
        return Parsed(row.number, shown[0], shown[1:], [], question, Marking(points=points))


def question_problems(question: Question, languages: Sequence[Locale]) -> list[RowProblem]:
    """The rules for publishing: what is imported is ready."""
    title = Line(ru="-", ky="-")
    content = SurveyContent(
        languages=list(languages),
        title=title,
        sections=[Section(id=uuid4(), title=title, questions=[question])],
    )
    return [problem.code for problem in problems(content)]


FORMATS: dict[AssessmentType, QuestionFormat] = {AssessmentType.SURVEY: SurveyQuestions()}
