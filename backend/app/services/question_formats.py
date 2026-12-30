"""What the columns of a question table mean: one format for tests and one for surveys, which
follows the template of the category.

`services/question_import.py` does everything that does not depend on the type.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol
from uuid import uuid4

from app.models.enums import AssessmentType, Locale
from app.schemas.category import QuestionTemplate
from app.schemas.survey import (
    SCALE_TYPES,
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
    section: Line | None = None
    required: bool = True


class QuestionFormat(Protocol):
    @property
    def has_sections(self) -> bool: ...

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
TYPE = {Locale.ru: "Тип вопроса", Locale.ky: "Суроонун түрү"}
CORRECT = {Locale.ru: "Правильные ответы", Locale.ky: "Туура жооптор"}
EXAMPLE = {
    Locale.ru: ["Как часто вы читаете?", "Никогда", "Редко", "Часто", "Каждый день"],
    Locale.ky: ["Канчалык көп окуйсуз?", "Эч качан", "Сейрек", "Көп", "Күн сайын"],
}


class ChoiceQuestions:
    """Question, Option A, Option B... The rest is up to the formats below."""

    has_sections = False

    @staticmethod
    def _suffix(language: Locale, languages: Sequence[Locale]) -> str:
        return f" ({language.upper()})" if len(languages) > 1 else ""

    @staticmethod
    def _line(row: Row, name: str, languages: Sequence[Locale]) -> dict[str, str]:
        cells = {one: row.cells.get(f"{name}_{one}") for one in languages}
        return {one: cell.text if cell else "" for one, cell in cells.items()}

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

    def _headings(self, languages: Sequence[Locale], locale: Locale, options: int) -> list[str]:
        # Both languages of one text stand together.
        names = [QUESTION[locale], *(f"{OPTION[locale]} {x}" for x in LETTERS[:options])]
        return [name + self._suffix(one, languages) for name in names for one in languages]

    def parse(self, row: Row, languages: Sequence[Locale], *, with_points: bool) -> Parsed:
        texts = [self._line(row, letter, languages) for letter in LETTERS]
        filled = [index for index, text in enumerate(texts) if any(text.values())]
        lines = [self._line(row, "question", languages), *(texts[index] for index in filled)]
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
        section = self._prepare(row, question, languages, found)
        found += question_problems(question, languages)
        correct = self._mark(row, question, found)
        parsed = Parsed(
            row.number,
            shown[0],
            shown[1:],
            question.type,
            found,
            correct=correct,
            section=section,
            required=question.required,
        )
        if not found:
            parsed.question = question
            parsed.marking = self._marking(question, correct, with_points)
        return parsed

    def _prepare(
        self,
        row: Row,
        question: Question,
        languages: Sequence[Locale],
        found: list[RowProblem],
    ) -> Line | None:
        """What the other columns of a survey say about the question; returns its section."""
        return None

    def _mark(self, row: Row, question: Question, found: list[RowProblem]) -> list[int]:
        """What the columns of a test add: the type and the places of the correct options."""
        return []

    def _marking(self, question: Question, correct: list[int], with_points: bool) -> Marking:
        return Marking()


SECTION = {Locale.ru: "Раздел", Locale.ky: "Бөлүм"}
REQUIRED = {Locale.ru: "Обязательный", Locale.ky: "Милдеттүү"}
YES = {"", "да", "ооба", "yes", "required", "обязательный", "милдеттүү"}
NO = {"нет", "жок", "no", "optional", "необязательный", "милдеттүү эмес"}
ANSWERS = {
    "": QuestionType.SINGLE_CHOICE,
    "single": QuestionType.SINGLE_CHOICE,
    "multiple": QuestionType.MULTIPLE_CHOICE,
    "text": QuestionType.LONG_TEXT,
}
HELP = {
    Locale.ru: {
        "one": "Одна строка — один вопрос с одним ответом.",
        "types": "Тип вопроса: SINGLE — один ответ, MULTIPLE — несколько, TEXT — ответ словами,"
        " без вариантов. Пустая ячейка — SINGLE.",
        "section": "Раздел — часть опроса, в которую встанет вопрос. Напишите его в каждой строке.",
        "some": "Нужны хотя бы два варианта. Заполняйте их по порядку, без пропусков.",
        "all": "В каждом вопросе нужны все варианты, их {count}.",
        "limit": "Вариантов может быть не больше {count}.",
        "more": "Вариантов может быть до десяти: добавьте столбцы «Вариант E», «Вариант F»"
        " и дальше.",
        "points": "Баллы сайт ставит сам: {points}. Это можно выключить при загрузке.",
        "required": "Обязательный: да или нет. Пустая ячейка — да.",
        "file": "Не используйте формулы. До 200 вопросов в одном файле.",
        "example": "Пример (этот лист не загружается):",
        "yes": "да",
        "no": "нет",
    },
    Locale.ky: {
        "one": "Бир сап — бир жообу бар бир суроо.",
        "types": "Суроонун түрү: SINGLE — бир жооп, MULTIPLE — бир нече, TEXT — сөз менен жооп,"
        " вариантсыз. Бош уяча — SINGLE.",
        "section": "Бөлүм — суроо кошулуучу сурамжылоонун бөлүгү. Аны ар бир сапка жазыңыз.",
        "some": "Жок дегенде эки вариант керек. Аларды ирети менен, калтырбай толтуруңуз.",
        "all": "Ар бир суроодо бардык варианттар керек, алардын саны — {count}.",
        "limit": "Варианттардын саны {count} ашпашы керек.",
        "more": "Варианттар онго чейин болушу мүмкүн: «Вариант E», «Вариант F» жана андан ары"
        " тилкелерин кошуңуз.",
        "points": "Упайларды сайт өзү коёт: {points}. Жүктөөдө муну өчүрсө болот.",
        "required": "Милдеттүү: ооба же жок. Бош уяча — ооба.",
        "file": "Формулаларды колдонбоңуз. Бир файлда 200гө чейин суроо.",
        "example": "Үлгү (бул барак жүктөлбөйт):",
        "yes": "ооба",
        "no": "жок",
    },
}
EXAMPLE_SECTION = {Locale.ru: "Чтение", Locale.ky: "Окуу"}
EXAMPLE_TEXT = {
    Locale.ru: "Какую книгу вы бы посоветовали?",
    Locale.ky: "Кайсы китепти сунуштайт элеңиз?",
}
NO_CATEGORY = QuestionTemplate(points=[0, 1, 2, 3])


class SurveyQuestions(ChoiceQuestions):
    """As the category of the survey says, or without one: up to ten options and points."""

    def __init__(self, category: QuestionTemplate | None = None) -> None:
        self.rules = category or NO_CATEGORY
        self.limit = category.options if category else len(LETTERS)
        self.points = category.points if category else list(range(len(LETTERS)))
        self.has_sections = self.rules.section

    def columns(self, languages: Sequence[Locale]) -> dict[str, list[str]]:
        # Also those the category does not have: skipping them silently would lose what they say.
        return super().columns(languages) | {
            "type": ["Question Type", *TYPE.values()],
            "required": ["Required", "Required/Optional", *REQUIRED.values()],
            "correct": ["Correct Answers", *CORRECT.values()],
            **{
                f"section_{one}": [
                    f"{word}{self._suffix(one, languages)}"
                    for word in ("Section", "Question Category", *SECTION.values())
                ]
                for one in languages
            },
        }

    def required(self, languages: Sequence[Locale]) -> set[str]:
        rules = self.rules
        return (
            super().required(languages)
            | ({f"section_{one}" for one in languages} if rules.section else set())
            | ({"required"} if rules.required else set())
            | ({"type"} if rules.types else set())
        )

    def template(
        self, languages: Sequence[Locale], locale: Locale
    ) -> tuple[list[str], list[list[str]]]:
        rules, words = self.rules, HELP[locale]

        def line(section: list[str], texts: list[str], type_: str, required: str) -> list[str]:
            """In the order of the columns: section, question, type, options, required."""
            place = len(languages)
            return [
                *(section if rules.section else []),
                *texts[:place],
                *([type_] if rules.types else []),
                *texts[place:],
                *([required] if rules.required else []),
            ]

        def example(one: Locale) -> list[str]:
            more = [f"{OPTION[one]} {n + 1}" for n in range(4, rules.options)]
            return [*EXAMPLE[one], *(more if rules.all_options else [""] * len(more))][
                : rules.options + 1
            ]

        texts = [t for all_ in zip(*(example(o) for o in languages), strict=True) for t in all_]
        sections = [EXAMPLE_SECTION[one] for one in languages]
        headings = line(
            [SECTION[locale] + self._suffix(one, languages) for one in languages],
            self._headings(languages, locale, rules.options),
            TYPE[locale],
            REQUIRED[locale],
        )
        examples = [line(sections, texts, "SINGLE", words["yes"])]
        if rules.types:
            blank = [""] * (rules.options * len(languages))
            asked = [EXAMPLE_TEXT[one] for one in languages]
            examples.append(line(sections, [*asked, *blank], "TEXT", words["no"]))
        points = ", ".join(
            f"{letter} — {n}"
            for letter, n in zip(LETTERS[: rules.options], self.points, strict=False)
        )
        notes = [
            words["types" if rules.types else "one"],
            words["section"] if rules.section else "",
            words["all" if rules.all_options else "some"].format(count=rules.options),
            words["more"] if self.limit > rules.options else "",
            words["limit"].format(count=self.limit)
            if self.limit == rules.options and not rules.all_options
            else "",
            words["points"].format(points=points) if self.points else "",
            words["required"] if rules.required else "",
            words["file"],
        ]
        return headings, [
            *([note] for note in notes if note),
            [],
            [words["example"]],
            headings,
            *examples,
        ]

    def _prepare(
        self,
        row: Row,
        question: Question,
        languages: Sequence[Locale],
        found: list[RowProblem],
    ) -> Line | None:
        rules = self.rules
        title = self._line(row, "section", languages)
        said = {name: row.cells[name].text for name in ("type", "required") if name in row.cells}
        extra = [
            "" if rules.section else "".join(title.values()),
            "" if rules.types else said.get("type", ""),
            "" if rules.required else said.get("required", ""),
            row.cells["correct"].text if "correct" in row.cells else "",
        ]
        if any(extra):
            found.append("column_unused")
        section = None
        if rules.section:
            section = Line.model_validate({one: text[:MAX_TEXT] for one, text in title.items()})
            if not all(title.values()):
                found.append("section_missing")
            if "too_long" not in found and any(len(text) > MAX_TEXT for text in title.values()):
                found.append("too_long")
        if rules.required:
            wanted = key(said["required"])
            question.required = wanted not in NO
            if wanted not in YES | NO:
                found.append("required_unknown")
        if rules.types:
            type_ = ANSWERS.get(key(said["type"]))
            if not type_:
                found.append("answer_type_unknown")
            elif type_ == QuestionType.LONG_TEXT:
                question.type = type_
                if question.options:
                    found.append("text_has_options")
                    question.options = []
                return section
            else:
                question.type = type_
        # Counted by the last one, wherever a gap may be.
        filled = [n for n, x in enumerate(LETTERS) if any(self._line(row, x, languages).values())]
        if filled and filled[-1] >= self.limit:
            found.append("options_too_many")
        elif rules.all_options and 2 <= len(filled) < rules.options and "option_gap" not in found:
            found.append("options_not_all")
        return section

    def _marking(self, question: Question, correct: list[int], with_points: bool) -> Marking:
        if not with_points or not self.points or question.type not in SCALE_TYPES:
            return Marking()
        # Kept by the id of the option, whatever its place later.
        pairs = zip(question.options, self.points, strict=False)
        return Marking(points={option.id: value for option, value in pairs})


TYPES = {
    "single": QuestionType.SINGLE_CHOICE,
    "один": QuestionType.SINGLE_CHOICE,
    "бир": QuestionType.SINGLE_CHOICE,
    "multiple": QuestionType.MULTIPLE_CHOICE,
    "несколько": QuestionType.MULTIPLE_CHOICE,
    "бир нече": QuestionType.MULTIPLE_CHOICE,
}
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


class TestQuestions(ChoiceQuestions):
    """With Question Type and Correct Answers."""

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

        headings = line(
            self._headings(languages, locale, IN_TEMPLATE), TYPE[locale], CORRECT[locale]
        )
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


def format_of(type_: AssessmentType, category: QuestionTemplate | None) -> QuestionFormat:
    return TestQuestions() if type_ == AssessmentType.TEST else SurveyQuestions(category)
