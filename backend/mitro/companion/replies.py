"""What a reader says back to the companion, in the app or in Telegram.

Plain rules choose one way: an order to the app, a plan, an answer or a kept thought. A thought is
saved as the reader's own words, like a reflection in the app. An order never is.
"""

from __future__ import annotations

import re
from typing import Any, Literal
from uuid import UUID

from mitro import events
from mitro.ai.answers import Question, answer_question
from mitro.ai.sarvam import SarvamClient
from mitro.companion import settings
from mitro.companion.pause import pause_days, quiet_text, wants_again
from mitro.companion.plan import make_plan, minutes_in, plan_text
from mitro.companion.recap import make_recap, recap_text
from mitro.db import Connection, Database
from mitro.languages import language_of, nfc, rule, texts, whole_words
from mitro.reading.books import get_book

_STOP = re.compile(
    r"^\W*(?:stop|unsubscribe|stop (?:the |these |sending )?(?:messages?|reminders?|it)"
    r"|don'?t (?:message|remind) me|ನಿಲ್ಲಿಸಿ|ನಿಲ್ಲಿಸು|ಸಂದೇಶ (?:ಬೇಡ|ನಿಲ್ಲಿಸಿ)|ಮೆಸೇಜ್ ಬೇಡ"
    r"|don[’‘ʼ]t (?:message|remind) me"  # The keyboard of a phone writes these.
    rf"|बंद करो|बंद करें|बंद कीजिए|मैसेज (?:मत भेजो|बंद करो)|{rule('stop')})\W*$",
    re.IGNORECASE,
)
_ASKS = re.compile(
    r"\?\s*$|^\W*(?:who|what|why|when|where|which|how|is|are|was|were|did|does|do(?! not)|can|could"
    r"|explain|tell me|translate)\b"
    r"|ಯಾಕೆ|ಏಕೆ|ಏನು|ಯಾರು|ಹೇಗೆ|ಎಲ್ಲಿ|ಯಾವ|ಅಂದ್ರೆ|क्यों|क्या|कौन|कैसे|कहाँ|कहां|मतलब"
    rf"|{whole_words('asks')}",
    re.IGNORECASE,
)
_NOTED = texts("noted")
_PAUSED = texts("paused")
_RESUMED = texts("resumed")
_NO_CHAT = texts("no_chat")

Way = Literal["paused", "quiet", "resumed", "help", "recap", "plan", "answer", "noted"]
# Orders to the app. They need no book, and their words are not reading history.
ORDERS: tuple[Way, ...] = ("paused", "quiet", "resumed", "help")
# The menu of the bot, in the order that it shows. scripts/setup_telegram.py sends it to Telegram.
COMMANDS: dict[str, dict[str, str]] = {
    name: texts(f"command.{name}") for name in ("recap", "books", "pause", "resume", "help", "stop")
}
CHAT_ONLY = ("books",)  # In the app, the reader chooses a book by its page.
_WAY_OF: dict[str, Way] = {
    "stop": "paused",
    "pause": "quiet",
    "resume": "resumed",
    "recap": "recap",
}
# The whole text must be the wish. "This summary of her life is sad" is a thought.
_RECAP = re.compile(
    r"^\W*(?:(?:please|can you|could you|i want|i need|give|show|tell|send|me|us|a|an|the|my|short"
    r"|quick|full)\s+)*(?:recap|summary|story so far|story (?:up ?to|till|until) (?:here|now)"
    r"|what (?:has )?happened (?:so far|till now|until now|up to now)"
    r"|remind me what (?:has )?happened(?: so far)?"
    r"|summari[sz]e (?:it|this|(?:the|my) (?:story|book))(?: for me)?)"
    r"(?:\s+(?:so far|please|(?:up ?to|till|until|of) (?:(?:the )?(?:story|book)|here|now|my page"
    r"|where i(?: have|'ve)? (?:read|stopped|am|got))))*\W*$"
    r"|^\W*(?:(?:ನನಗೆ|ದಯವಿಟ್ಟು)\s+)?(?:(?:ಇಲ್ಲಿಯವರೆಗಿನ|ಇದುವರೆಗಿನ|ಈವರೆಗಿನ)\s+)?(?:ಕಥೆಯ\s+)?ಸಾರಾಂಶ"
    r"(?:\s+(?:ಕೊಡಿ|ಕೊಡು|ಹೇಳಿ|ಹೇಳು|ಬೇಕು))?\W*$"
    r"|^\W*(?:ಇಲ್ಲಿಯವರೆಗಿನ|ಇದುವರೆಗಿನ|ಈವರೆಗಿನ)\s+ಕಥೆ(?:\s+(?:ಕೊಡಿ|ಹೇಳಿ|ಹೇಳು|ಬೇಕು|ಏನು))?\W*$"
    r"|^\W*(?:ಇಲ್ಲಿಯವರೆಗೆ|ಇದುವರೆಗೆ|ಈವರೆಗೆ)\s+ಏನಾಯಿತು\W*$"
    r"|^\W*(?:(?:मुझे|कृपया)\s+)?(?:(?:अब|यहाँ|यहां) तक (?:की|का)\s+)(?:कहानी|सारांश)"
    r"(?:\s+(?:बताओ|बताइए|बताएं|सुनाओ|सुनाइए|दो|दीजिए|चाहिए|क्या है))?\W*$"
    r"|^\W*(?:(?:मुझे|कृपया)\s+)?(?:कहानी का\s+)?सारांश(?:\s+(?:बताओ|बताइए|दो|दीजिए|चाहिए))?\W*$"
    r"|^\W*(?:अब|यहाँ|यहां) तक क्या(?: क्या)? हुआ\W*$"
    rf"|^\W*(?:{rule('recap')})\W*$",
    re.IGNORECASE,
)
_HELP = texts("help")


def help_text(language: str, chat: bool) -> str:
    menu = "\n".join(
        f"/{name}: {words[language]}"
        for name, words in COMMANDS.items()
        if chat or name not in CHAT_ONLY
    )
    return f"{_HELP[language]}\n\n{menu}"


def choose_way(text: str) -> Way:
    # A command is an order to the app, also a mistyped one. It is never a thought of the reader.
    if command := re.match(r"/(\w+)", text):
        return _WAY_OF.get(command[1].lower(), "help")
    text = nfc(text)
    if _STOP.match(text):
        return "paused"
    if pause_days(text):
        return "quiet"
    if wants_again(text):
        return "resumed"
    if _RECAP.match(text):
        return "recap"
    if minutes_in(text):
        return "plan"
    return "answer" if _ASKS.search(text) else "noted"


async def obey(
    conn: Connection, reader_id: UUID, way: Way, text: str, *, chat: bool = False
) -> dict[str, Any]:
    """One of the ORDERS. An order about the messages changes them for the app and for the chat."""
    prefs = await settings.get_settings(conn, reader_id)
    language = language_of(text, prefs["answer_language"])
    if way == "help":
        return {"kind": way, "text": help_text(language, chat)}
    if way == "resumed" and not prefs["linked"]:
        return {"kind": "paused", "text": _NO_CHAT[language]}
    if way == "resumed":
        await settings.pause(conn, reader_id, 0)
        await settings.update_settings(conn, reader_id, {"push_enabled": True})
        return {"kind": way, "text": _RESUMED[language]}
    if way == "quiet" and prefs["push_enabled"]:
        days = pause_days(text) or 1
        await settings.pause(conn, reader_id, days)
        return {"kind": way, "text": quiet_text(days, language)}
    # To pause messages that are off must not turn them on again later.
    await settings.update_settings(conn, reader_id, {"push_enabled": False})
    return {"kind": "paused", "text": _PAUSED[language]}


async def reply(
    db: Database,
    sarvam: SarvamClient,
    reader_id: UUID,
    book_id: UUID,
    *,
    text: str,
    input_mode: Literal["text", "voice"],
    transcript_event_id: UUID | None,
    key: str,
) -> dict[str, Any]:
    way = choose_way(text)
    async with db.reader_tx(reader_id) as conn:
        prefs = await settings.get_settings(conn, reader_id)
        language = language_of(text, prefs["answer_language"])
        book = await get_book(conn, reader_id, book_id)
        if way not in ("answer", "noted") and transcript_event_id:
            # An order to the app is not reading history, so its words are not kept.
            await conn.execute(
                "delete from reader_events where event_id = %s and reader_id = %s"
                " and event_type = 'VOICE_TRANSCRIBED'",
                (transcript_event_id, reader_id),
            )
        if way in ORDERS:
            return await obey(conn, reader_id, way, text)
        if way == "plan":
            day = settings.local_day(prefs["timezone"])
            pace = prefs["words_per_minute"]
            plan = await make_plan(conn, reader_id, book_id, minutes_in(text) or 1, pace, day)
            return {"kind": way, "text": plan_text(plan, language), "plan": plan}
        if way == "noted":
            await events.record(
                conn,
                reader_id,
                events.ReflectionRecorded(text=text, transcript_event_id=transcript_event_id),
                f"reply:{key}",
                book_id=book_id,
                passage_id=book["current_passage_id"],
            )
            return {"kind": way, "text": _NOTED[language]}
    if way == "recap":
        recap = await make_recap(db, sarvam, reader_id, book_id, language)
        return {"kind": way, "text": recap_text(recap), "recap": recap}
    question = Question(
        text=text,
        answer_language=language,
        input_mode=input_mode,
        selections=[],
        preset=None,
        transcript_event_id=transcript_event_id,
        session_id=None,
        key=f"reply-{key}",
    )
    answer = await answer_question(db, sarvam, reader_id, book_id, question)
    return {"kind": way, "text": answer["answer"], "answer": answer}


async def stop_messages(db: Database, reader_id: UUID, text: str) -> str | None:
    """A reader without an open book can also stop the messages. None: the text is no stop."""
    if choose_way(text) != "paused":
        return None
    async with db.reader_tx(reader_id) as conn:
        prefs = await settings.get_settings(conn, reader_id)
        await settings.update_settings(conn, reader_id, {"push_enabled": False})
    return _PAUSED[language_of(text, prefs["answer_language"])]
