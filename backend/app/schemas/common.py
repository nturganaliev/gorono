from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints


def text_type(maximum: int, minimum: int = 1) -> StringConstraints:
    # PostgreSQL cannot store NUL characters.
    return StringConstraints(
        strip_whitespace=True, min_length=minimum, max_length=maximum, pattern=r"^[^\x00]*$"
    )


Name = Annotated[str, text_type(100)]
OptionalName = Annotated[str, text_type(100, 0)]
Title = Annotated[str, text_type(255)]
Code = Annotated[str, text_type(32)]
Address = Annotated[str, text_type(500, 0)]
Email = Annotated[EmailStr, Field(max_length=320), AfterValidator(str.lower)]
NewPassword = Annotated[str, Field(min_length=10, max_length=128)]
Password = Annotated[str, Field(min_length=1, max_length=128)]
Token = Annotated[str, Field(min_length=1, max_length=128)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int


class Accepted(BaseModel):
    """The same answer whether or not the email is known."""

    status: str = "accepted"
