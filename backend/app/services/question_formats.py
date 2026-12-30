"""What the columns of a question table mean. One format for each type of assessment.

`services/question_import.py` does everything that does not depend on the type.
"""

import re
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
from app.services.spreadsheet import Row, key

MAX_TEXT = 1000


@dataclass
class Parsed:
    number: int
    text: Line
    options: list[Line]
    type: QuestionType
    problems: list[RowProblem]
    question: Question | None = None  # only without problems
    correct: list[int] = field(default_factory=list)  # places of the correct options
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
        correct = self._mark(row, question, found)
        parsed = Parsed(row.number, shown[0], shown[1:], question.type, found, correct=correct)
        if not found:
            parsed.question = question
            parsed.marking = self._marking(question, correct, with_points)
        return parsed

    def _mark(self, row: Row, question: Question, found: list[RowProblem]) -> list[int]:
        """What the columns of a test add: the type and the places of the correct options."""
        return []

    def _marking(self, question: Question, correct: list[int], with_points: bool) -> Marking:
        # A is 0, B is 1 and so on. Kept by the id of the option, whatever its place later.
        options = question.options if with_points else []
        return Marking(points={option.id: n for n, option in enumerate(options)})


TYPES = {
    "single": QuestionType.SINGLE_CHOICE,
    "один": QuestionType.SINGLE_CHOICE,
    "бир": QuestionType.SINGLE_CHOICE,
    "multiple": QuestionType.MULTIPLE_CHOICE,
    "несколько": QuestionType.MULTIPLE_CHOICE,
    "бир нече": QuestionType.MULTIPLE_CHOICE,
}
TYPE = {Locale.ru: "Тип вопроса", Locale.ky: "Суроонун түрү"}
CORRECT = {Locale.ru: "Правильные ответы", Locale.ky: "Туура жооптор"}
TEST_HELP = {
    Locale.ru: [
        ["Одна строка — один вопрос теста."],
        ["Тип вопроса: SINGLE — один правильный ответ, MULTIPLE — два или больше."],
        ["Нужны хотя бы два варианта. Заполняйте их по порядку, без пропусков."],
        ["Вариантов может быть до десяти: добавьте столбцы «Вариант E», «Вариант F» и дальше."],
        ["Правильные ответы: английские буквы вариантов через запятую, например B или A,C."],
        ["Не используйте формулы. До 200 вопросов в одном файле."],
        [],
        ["Примеры (этот лист не загружается):"],
    ],
    Locale.ky: [
        ["Бир сап — тесттин бир суроосу."],
        ["Суроонун түрү: SINGLE — бир туура жооп, MULTIPLE — эки же андан көп."],
        ["Жок дегенде эки вариант керек. Аларды ирети менен, калтырбай толтуруңуз."],
        [
            "Варианттар онго чейин болушу мүмкүн: «Вариант E», «Вариант F» жана андан ары"
            " тилкелерин кошуңуз."
        ],
        ["Туура жооптор: варианттардын англисче тамгалары үтүр менен, мисалы B же A,C."],
        ["Формулаларды колдонбоңуз. Бир файлда 200гө чейин суроо."],
        [],
        ["Үлгүлөр (бул барак жүктөлбөйт):"],
    ],
}
TEST_EXAMPLES = [
    (
        {
            Locale.ru: ["Сколько будет 2 + 2?", "3", "4", "5", "6"],
            Locale.ky: ["2 + 2 канча болот?", "3", "4", "5", "6"],
        },
        "SINGLE",
        "B",
    ),
    (
        {
            Locale.ru: ["Какие числа чётные?", "2", "3", "4", "5"],
            Locale.ky: ["Кайсы сандар жуп?", "2", "3", "4", "5"],
        },
        "MULTIPLE",
        "A,C",
    ),
]


class TestQuestions(SurveyQuestions):
    """The same, with Question Type and Correct Answers."""

    __test__ = False  # not a test of pytest

    def columns(self, languages: Sequence[Locale]) -> dict[str, list[str]]:
        return super().columns(languages) | {
            "type": ["Question Type", *TYPE.values()],
            "correct": ["Correct Answers", *CORRECT.values()],
        }

    def required(self, languages: Sequence[Locale]) -> set[str]:
        return super().required(languages) | {"type", "correct"}

    def template(
        self, languages: Sequence[Locale], locale: Locale
    ) -> tuple[list[str], list[list[str]]]:
        def line(texts: list[str], type_: str, correct: str) -> list[str]:
            """The type stands after the question, which has a column for each language."""
            place = len(languages)
            return [*texts[:place], type_, *texts[place:], correct]

        headings = line(super().template(languages, locale)[0], TYPE[locale], CORRECT[locale])
        examples = [
            line(
                [
                    text
                    for both in zip(*(texts[one] for one in languages), strict=True)
                    for text in both
                ],
                type_,
                correct,
            )
            for texts, type_, correct in TEST_EXAMPLES
        ]
        return headings, [*TEST_HELP[locale], headings, *examples]

    def _mark(self, row: Row, question: Question, found: list[RowProblem]) -> list[int]:
        type_ = TYPES.get(key(row.cells["type"].text))
        if type_:
            question.type = type_
        else:
            found.append("type_unknown")
        written = re.sub(r"[\s,;]", "", row.cells["correct"].text).upper()
        if re.search("[А-ЯЁӨҮҢ]", written):
            # В looks like B but may be meant as the third letter: А, Б, В.
            found.append("letters_cyrillic")
            return []
        if set(written) - set(LETTERS) or len(set(written)) != len(written):
            found.append("letters_unknown")
            return []
        places = sorted(LETTERS.index(letter) for letter in written)
        if places and places[-1] >= len(question.options):
            found.append("letters_empty")
            return []
        if type_ and (
            len(places) < 2 if type_ == QuestionType.MULTIPLE_CHOICE else len(places) != 1
        ):
            found.append("correct_missing")
        return places

    def _marking(self, question: Question, correct: list[int], with_points: bool) -> Marking:
        return Marking(correct={question.options[place].id for place in correct})


def question_problems(question: Question, languages: Sequence[Locale]) -> list[RowProblem]:
    """The rules for publishing: what is imported is ready."""
    title = Line(ru="-", ky="-")
    content = SurveyContent(
        languages=list(languages),
        title=title,
        sections=[Section(id=uuid4(), title=title, questions=[question])],
    )
    return [problem.code for problem in problems(content)]


FORMATS: dict[AssessmentType, QuestionFormat] = {
    AssessmentType.SURVEY: SurveyQuestions(),
    AssessmentType.TEST: TestQuestions(),
}
