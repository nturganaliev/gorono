"""Points for the answers of a survey (ADR 0015, 0017).

Always from the published version and by the id of the chosen option. A question nobody had to
answer, and which this person left out, counts neither for the points nor for the maximum.
"""

from collections.abc import Iterable, Mapping
from typing import Any
from uuid import UUID

from app.schemas.results import Average, Score
from app.schemas.survey import SCALE_TYPES, Marking, SurveyContent


class Scoring:
    """The points of one published version."""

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

    def of(self, answers: Mapping[str, Any]) -> Score:
        given = {id_: answers[str(id_)] for id_ in self.maximums if answers.get(str(id_))}
        points = sum(self.points[UUID(option)] for option in given.values())
        maximum = sum(self.maximums[id_] for id_ in given)
        return Score(points=points, maximum=maximum, percent=_percent(points, maximum))

    def average(self, responses: Iterable[Mapping[str, Any]]) -> Average | None:
        """Every answer weighs the same, however many optional questions it left out."""
        scores = [score for score in map(self.of, responses) if score.percent is not None]
        if not self or not scores:
            return None
        return Average(
            responses=len(scores),
            points=round(sum(score.points for score in scores) / len(scores), 1),
            maximum=round(sum(score.maximum for score in scores) / len(scores), 1),
            percent=round(
                sum(100 * score.points / score.maximum for score in scores) / len(scores), 1
            ),
        )


def _percent(points: int, maximum: int) -> float | None:
    return round(100 * points / maximum, 1) if maximum else None
