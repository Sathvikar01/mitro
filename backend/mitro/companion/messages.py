"""The short messages of the chat, besides the briefing. Plain code: no model and no cost.

The database says which message is due (`app.due_message`). This module writes its words, from what
is true at this moment. When nothing fits any more, it gives None, and then nothing is sent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from mitro.companion.assembly import place_and_time
from mitro.companion.briefing import Day, facts_of
from mitro.db import Connection

# The words of a button, and what it opens (an address) or sends (a command).
Button = tuple[str, str]

LAST_STEP = "14"

_BUTTONS = {
    "open": {"en": "Continue reading", "kn": "ಓದು ಮುಂದುವರಿಸಿ", "hi": "पढ़ना जारी रखें"},
    "story": {"en": "Story so far", "kn": "ಇಲ್ಲಿಯವರೆಗಿನ ಕಥೆ", "hi": "अब तक की कहानी"},
    "pause": {"en": "Pause for a week", "kn": "ಒಂದು ವಾರ ವಿರಾಮ", "hi": "एक हफ़्ते का विराम"},
}
# The number stands there once, as a fact. There is no blame, and no question why.
_AWAY = {
    "en": "It has been {days} days since your last reading. {place}",
    "kn": "ನೀವು ಕೊನೆಯದಾಗಿ ಓದಿ {days} ದಿನಗಳಾಗಿವೆ. {place}",
    "hi": "आपको पिछली बार पढ़े हुए {days} दिन हो गए हैं। {place}",
}
_LAST = {
    "en": "This is my last message until you read again. Your place is kept.",
    "kn": "ನೀವು ಮತ್ತೆ ಓದುವವರೆಗೆ ಇದು ನನ್ನ ಕೊನೆಯ ಸಂದೇಶ. ನೀವು ನಿಲ್ಲಿಸಿದ ಜಾಗ ಹಾಗೆಯೇ ಇರುತ್ತದೆ.",
    "hi": "जब तक आप फिर से नहीं पढ़ते, यह मेरा आख़िरी संदेश है। आपकी जगह सुरक्षित है।",
}


@dataclass(frozen=True, slots=True)
class Message:
    kind: str
    about: str | None  # Written down with the delivery, so that it does not come twice.
    text: str
    buttons: list[Button] = field(default_factory=list)


def open_button(app_url: str, language: str, book_id: UUID) -> Button:
    return _BUTTONS["open"][language], f"{app_url}/read/{book_id}"


def story_button(language: str, book_id: UUID) -> Button:
    return _BUTTONS["story"][language], f"/recap {book_id}"


def pause_button(language: str) -> Button:
    return _BUTTONS["pause"][language], "/pause 7"


async def write_message(
    conn: Connection, day: Day | None, kind: str, about: str | None, app_url: str
) -> Message | None:
    if day is None:
        return None
    if kind == "away":
        return await _away(conn, day, about, app_url)
    return None


async def _away(conn: Connection, day: Day, step: str | None, app_url: str) -> Message | None:
    row = await (
        await conn.execute(
            "select %s::date - (max(updated_at) at time zone %s)::date as days"
            " from reading_progress where reader_id = %s",
            (day.date, day.timezone, day.reader),
        )
    ).fetchone()
    days = row["days"] if row else None
    if days is None or days < 2:
        return None  # The reader came back in the last seconds.
    place = place_and_time(await facts_of(conn, day), day.language)
    text = _AWAY[day.language].format(days=days, place=place)
    book_id = day.book["id"]
    buttons = [open_button(app_url, day.language, book_id), story_button(day.language, book_id)]
    if step == LAST_STEP:
        text += f"\n\n{_LAST[day.language]}"
    else:
        buttons.append(pause_button(day.language))
    return Message("away", step, text, buttons)
