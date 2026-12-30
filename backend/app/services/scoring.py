"""Points for the answers (ADR 0015, 0017, 0021).

Always from the published version and by the id of the chosen option. Surveys and tests count
differently, so each has its own class.
"""

from collections.abc import Iterable, Mapping
from fractions import Fraction
from typing import Any
from uuid import UUID

from app.models.enums import AssessmentType
from app.schemas.assignment import Score
from app.schemas.results import Average
from app.schemas.survey import CHOICE_TYPES, SCALE_TYPES, Marking, SurveyContent

StoredAnswers = Mapping[str, Any]


class Scoring:
    """A survey: the sum of the points of the chosen options.

    A question nobody had to answer, and which this person left out, counts neither for the
    points nor for the maximum.
    """

    def __init__(self, content: SurveyContent, marking: Marking) -> None:
        self.points = marking.points
        self.maximums = {
            question.id: max(self.points[option.id] for option in question.options)
            for section in content.sections
            for question in section.questions
            if question.type in SCALE_TYPES
            and question.options
            and all(option.id in self.points for option in question.options)
        }

    def __bool__(self) -> bool:
        return bool(self.maximums)

    def earned(self, question_id: UUID, answers: StoredAnswers) -> Fraction | None:
        """None: this question does not count for this person."""
        chosen = answers.get(str(question_id))
        return Fraction(self.points[UUID(chosen)]) if chosen else None

    def _exact(self, answers: StoredAnswers) -> tuple[Fraction, int]:
        given = {id_: self.earned(id_, answers) for id_ in self.maximums}
        counted = {id_: points for id_, points in given.items() if points is not None}
        return sum(counted.values(), Fraction()), sum(self.maximums[id_] for id_ in counted)

    def total(self, answers: StoredAnswers) -> Fraction:
        return self._exact(answers)[0]

    def of(self, answers: StoredAnswers) -> Score:
        points, maximum = self._exact(answers)
        return Score(
            points=int(points) if points.is_integer() else round(float(points), 2),
            maximum=maximum,
            percent=round(float(100 * points / maximum), 1) if maximum else None,
        )

    def average(self, responses: Iterable[StoredAnswers]) -> Average | None:
        """Every answer weighs the same, however many optional questions it left out."""
        scores = [(points, most) for points, most in map(self._exact, responses) if most]
        if not scores:
            return None

        def mean(values: Iterable[Fraction | int]) -> float:
            return round(float(sum(values, Fraction()) / len(scores)), 1)

        return Average(
            responses=len(scores),
            points=mean(points for points, _ in scores),
            maximum=mean(most for _, most in scores),
            percent=mean(100 * points / most for points, most in scores),
        )


class TestScoring(Scoring):
    """A test: one point for each question. What is left out earns nothing but still counts.

    The whole point is for exactly the correct options. With partial credit, some of several
    correct answers earn (correct ones chosen - wrong ones chosen) / all correct ones, and
    never less than nothing.
    """

    __test__ = False  # not a test of pytest

    def __init__(self, content: SurveyContent, marking: Marking) -> None:
        self.points = {}
        self.partial_credit = marking.partial_credit
        self.correct = {
            question.id: {str(o.id) for o in question.options if o.id in marking.correct}
            for section in content.sections
            for question in section.questions
            if question.type in CHOICE_TYPES
        }
        self.maximums = dict.fromkeys(self.correct, 1)

    def earned(self, question_id: UUID, answers: StoredAnswers) -> Fraction:
        value = answers.get(str(question_id)) or []
        chosen = set(value if isinstance(value, list) else [value])
        correct = self.correct[question_id]
        if chosen == correct:
            return Fraction(1)
        if not self.partial_credit:
            return Fraction()
        right = len(chosen & correct)
        return max(Fraction(right - len(chosen - correct), len(correct)), Fraction())


def scoring_of(type_: AssessmentType, content: SurveyContent, marking: Marking) -> Scoring:
    return (TestScoring if type_ == AssessmentType.TEST else Scoring)(content, marking)
