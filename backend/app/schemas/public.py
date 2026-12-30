"""What a visitor with a public link sends and gets. Never points or anything about others."""

import re
from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel

from app.models.enums import AnonymityMode
from app.schemas.assignment import Answers
from app.schemas.common import Input, text_type
from app.schemas.survey import SurveyContent

WORD = re.compile(r"[^\W\d_]+(?:[-'’.][^\W\d_]*)*")


def full_name(value: str) -> str:
    """At least a surname and a name. A link or a number is not a name."""
    words = value.split()
    if len(words) < 2 or not all(WORD.fullmatch(word) for word in words):
        raise ValueError("Write the surname and the name in letters")
    return " ".join(words)


FullName = Annotated[str, text_type(200), AfterValidator(full_name)]


class PublicSurvey(BaseModel):
    content: SurveyContent  # with the options in the order of this visit
    anonymity_mode: AnonymityMode
    due_at: datetime | None
    seconds_left: int | None
    grace_seconds: int
    once: bool  # the page asks not to answer twice; there is no account to check it by


class PublicAnswersInput(Input):
    # Chosen by the browser when the page opens: gives the order of the options, and a repeated
    # request cannot count twice. Not stored with the answer.
    visit: UUID
    full_name: FullName | None = None
    answers: Answers
