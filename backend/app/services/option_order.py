"""The order of the options, different for every person (ADR 0018).

It is computed from the person and the attempt and not drawn at random: reopening the page
gives the same order, and for an anonymous survey nothing has to be stored.
"""

import hashlib
from collections.abc import Mapping, Sequence
from uuid import UUID

from app.schemas.survey import Question, SurveyContent

Order = dict[str, list[str]]  # option ids by question id, only for shuffled questions


def order_for(content: SurveyContent, assignment_id: UUID, user_id: UUID, attempt: int) -> Order:
    if not content.shuffle_options:
        return {}

    def place(option: str) -> bytes:
        return hashlib.sha256(f"{assignment_id}:{user_id}:{attempt}:{option}".encode()).digest()

    return {
        str(question.id): sorted((str(option.id) for option in question.options), key=place)
        for section in content.sections
        for question in section.questions
        if question.options and not question.keep_order
    }


def arranged(content: SurveyContent, order: Mapping[str, Sequence[str]]) -> SurveyContent:
    """The same content with the options in this order. Ids, and so the answers, do not change."""

    def arrange(question: Question) -> Question:
        places = {id_: place for place, id_ in enumerate(order.get(str(question.id), ()))}
        if not places:
            return question
        options = sorted(question.options, key=lambda option: places[str(option.id)])
        return question.model_copy(update={"options": options})

    sections = [
        section.model_copy(update={"questions": [arrange(q) for q in section.questions]})
        for section in content.sections
    ]
    return content.model_copy(update={"sections": sections})
