from typing import Annotated

from pydantic import StringConstraints

from app.models.enums import Locale
from app.schemas.common import Input, Output, text_type

TextKey = Annotated[str, StringConstraints(max_length=100, pattern=r"^\w+(\.\w+)+$")]
SiteTextLine = Annotated[str, text_type(4000)]

Texts = dict[Locale, dict[str, str]]


class TextsOut(Output):
    changed: Texts
    # The pages carry their own originals; the letters are written here.
    letters: Texts


class TextInput(Input):
    """Nothing instead of a text brings the original back."""

    key: TextKey
    ru: SiteTextLine | None
    ky: SiteTextLine | None
