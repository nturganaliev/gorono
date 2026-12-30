"""Categories of surveys, and the Excel table each of them offers (ADR 0022)."""

from typing import Annotated
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.common import Input, Output, text_type

Text = Annotated[str, text_type(500, 0)]
CategoryName = Annotated[str, text_type(200)]


class QuestionTemplate(Input):
    """The columns of the table and the rules for its rows. Used only while a file is loaded."""

    options: int = Field(default=4, ge=2, le=10)  # as many columns, and no more answers
    all_options: bool = False  # every question must fill all of them
    # For A, B, C and so on; none if the category does not count points.
    points: list[Annotated[int, Field(ge=0, le=1000)]] = Field(default_factory=list)
    section: bool = False  # a column that says which part of the survey the question goes to
    required: bool = False  # a column that says whether an answer must be given
    types: bool = False  # a column that allows several answers and answers in words

    @model_validator(mode="after")
    def points_match_options(self) -> "QuestionTemplate":
        if self.points and len(self.points) != self.options:
            raise ValueError("Points are needed for every option or for none")
        return self


class CategoryInput(Input):
    name_ru: CategoryName
    name_ky: CategoryName
    description_ru: Text = ""
    description_ky: Text = ""
    template: QuestionTemplate = QuestionTemplate()
    is_active: bool = True


class CategoryOut(Output):
    id: UUID
    name_ru: str
    name_ky: str
    description_ru: str
    description_ky: str
    template: QuestionTemplate
    is_active: bool


class CategoryListItem(CategoryOut):
    survey_count: int
