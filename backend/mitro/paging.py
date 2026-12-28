"""Long lists come in pages, newest first. A page starts after the last row of the page before it.

The place in a list is a time and an id, so rows with the same time are not lost or shown twice,
and a new row at the top does not move the pages below it.
"""

from __future__ import annotations

import re
from datetime import datetime
from uuid import UUID

from mitro.errors import ApiError

PAGE = 100


def mark(at: datetime, id_: UUID) -> str:
    return f"{at.isoformat()}_{id_}"


def after(before: str | None) -> tuple[datetime | None, UUID | None]:
    """The time and the id in a mark. The web can also make one from the fields of a row."""
    if before is None:
        return None, None
    time, _, id_ = before.partition("_")
    try:
        at = datetime.fromisoformat(re.sub(r" (?=\d\d:?\d\d$)", "+", time))
        if at.tzinfo is None:
            raise ValueError
        return at, UUID(id_)
    except ValueError as error:
        raise ApiError(422, "invalid_page", "This part of the list does not exist.") from error
