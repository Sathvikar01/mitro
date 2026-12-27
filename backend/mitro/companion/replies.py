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
from mitro.companion.plan import make_plan, minutes_in, plan_text
from mitro.db import Database
from mitro.reading.books import get_book

_STOP = re.compile(
    r"^\W*(?:stop|unsubscribe|stop (?:the |these |sending )?(?:messages?|reminders?|it)"
    r"|don'?t (?:message|remind) me|ನಿಲ್ಲಿಸಿ|ನಿಲ್ಲಿಸು|ಸಂದೇಶ (?:ಬೇಡ|ನಿಲ್ಲಿಸಿ)|ಮೆಸೇಜ್ ಬೇಡ"
    r"|बंद करो|बंद करें|बंद कीजिए|मैसेज (?:मत भेजो|बंद करो))\W*$",
    re.IGNORECASE,
)
_ASKS = re.compile(
    r"\?\s*$|^\W*(?:who|what|why|when|where|which|how|is|are|was|were|did|does|do(?! not)|can|could"
    r"|explain|tell me|translate)\b"
    r"|ಯಾಕೆ|ಏಕೆ|ಏನು|ಯಾರು|ಹೇಗೆ|ಎಲ್ಲಿ|ಯಾವ|ಅಂದ್ರೆ|क्यों|क्या|कौन|कैसे|कहाँ|कहां|मतलब",
    re.IGNORECASE,
)
_NOTED = {
    "en": "I kept your words with this book. You can delete them on the History page.",
    "kn": "ನಿಮ್ಮ ಮಾತನ್ನು ಈ ಪುಸ್ತಕದ ಜೊತೆ ಇಟ್ಟಿದ್ದೇನೆ. History ಪುಟದಲ್ಲಿ ಅದನ್ನು ಅಳಿಸಬಹುದು.",
    "hi": "आपकी बात इस किताब के साथ रख ली है। History पेज पर इसे मिटाया जा सकता है।",
}
_PAUSED = {
    "en": "The messages are off. Your briefing is still in the app when you want it.",
    "kn": "ಸಂದೇಶಗಳು ನಿಂತಿವೆ. ಬೇಕಾದಾಗ ನಿಮ್ಮ ಸಾರಾಂಶ ಆ್ಯಪ್‌ನಲ್ಲಿ ಇರುತ್ತದೆ.",
    "hi": "मैसेज बंद हैं। आपकी ब्रीफ़िंग ऐप में मिलती रहेगी।",
}

Way = Literal["paused", "help", "plan", "answer", "noted"]
# The menu of the bot, in the order that it shows. scripts/setup_telegram.py sends it to Telegram.
COMMANDS: dict[str, dict[str, str]] = {
    "help": {
        "en": "What you can write here",
        "kn": "ಇಲ್ಲಿ ಏನು ಬರೆಯಬಹುದು",
        "hi": "यहाँ क्या लिख सकते हैं",
    },
    "stop": {
        "en": "End the messages",
        "kn": "ಸಂದೇಶಗಳನ್ನು ನಿಲ್ಲಿಸಿ",
        "hi": "संदेश बंद करें",
    },
}
_WAY_OF: dict[str, Way] = {"stop": "paused"}
_HELP = {
    "en": "Ask about your book, by typing or by voice. Say “I have ten minutes” for a plan. Any"
    " other words are kept as your thought about the book.",
    "kn": "ನಿಮ್ಮ ಪುಸ್ತಕದ ಬಗ್ಗೆ ಬರೆದು ಅಥವಾ ಮಾತನಾಡಿ ಕೇಳಿ. ಓದುವ ಯೋಜನೆಗೆ “ನನಗೆ ಹತ್ತು ನಿಮಿಷ ಇದೆ” ಎಂದು ಹೇಳಿ."
    " ಬೇರೆ ಮಾತುಗಳನ್ನು ಪುಸ್ತಕದ ಬಗ್ಗೆ ನಿಮ್ಮ ಅನಿಸಿಕೆ ಎಂದು ಇಟ್ಟುಕೊಳ್ಳುತ್ತೇನೆ.",
    "hi": "अपनी किताब के बारे में लिखकर या बोलकर पूछिए। पढ़ने की योजना के लिए “मेरे पास दस मिनट हैं” कहिए।"
    " बाकी बातें किताब पर आपके विचार के रूप में रखी जाती हैं।",
}


def help_text(language: str) -> str:
    menu = "\n".join(f"/{name}: {words[language]}" for name, words in COMMANDS.items())
    return f"{_HELP[language]}\n\n{menu}"


def choose_way(text: str) -> Way:
    # A command is an order to the app, also a mistyped one. It is never a thought of the reader.
    if command := re.match(r"/(\w+)", text):
        return _WAY_OF.get(command[1].lower(), "help")
    if _STOP.match(text):
        return "paused"
    if minutes_in(text):
        return "plan"
    return "answer" if _ASKS.search(text) else "noted"


def language_of(text: str, usual: str) -> str:
    """The script of the reply decides. Latin letters can be any of the three languages."""
    if re.search(r"[\u0c80-\u0cff]", text):
        return "kn"
    if re.search(r"[\u0900-\u097f]", text):
        return "hi"
    return usual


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
        if way == "paused":
            await settings.update_settings(conn, reader_id, {"push_enabled": False})
            return {"kind": way, "text": _PAUSED[language]}
        if way == "help":
            return {"kind": way, "text": help_text(language)}
        if way == "plan":
            day = settings.local_day(prefs["timezone"])
            plan = await make_plan(conn, reader_id, book_id, minutes_in(text) or 1, day)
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
    question = Question(
        text=text[:600],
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
