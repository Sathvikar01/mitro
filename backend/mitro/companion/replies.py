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
_RESUMED = {
    "en": "The messages are on again. You get one a day at most.",
    "kn": "ಸಂದೇಶಗಳು ಮತ್ತೆ ಶುರುವಾಗಿವೆ. ದಿನಕ್ಕೆ ಹೆಚ್ಚೆಂದರೆ ಒಂದು ಬರುತ್ತದೆ.",
    "hi": "मैसेज फिर से चालू हैं। दिन में ज़्यादा से ज़्यादा एक आएगा।",
}
_NO_CHAT = {
    "en": "No Telegram chat is connected. You can connect one in Settings.",
    "kn": "ಯಾವ ಟೆಲಿಗ್ರಾಂ ಚಾಟ್ ಕೂಡ ಸೇರಿಲ್ಲ. Settings ಪುಟದಲ್ಲಿ ಸೇರಿಸಬಹುದು.",
    "hi": "कोई टेलीग्राम चैट नहीं जुड़ी है। Settings पेज पर जोड़ सकते हैं।",
}

Way = Literal["paused", "quiet", "resumed", "help", "recap", "plan", "answer", "noted"]
# Orders to the app. They need no book, and their words are not reading history.
ORDERS: tuple[Way, ...] = ("paused", "quiet", "resumed", "help")
# The menu of the bot, in the order that it shows. scripts/setup_telegram.py sends it to Telegram.
COMMANDS: dict[str, dict[str, str]] = {
    "recap": {
        "en": "The story so far, up to your page",
        "kn": "ನಿಮ್ಮ ಪುಟದವರೆಗಿನ ಕಥೆ",
        "hi": "आपके पन्ने तक की कहानी",
    },
    "books": {
        "en": "Choose the book for this chat",
        "kn": "ಈ ಚಾಟ್‌ಗೆ ಪುಸ್ತಕ ಆರಿಸಿ",
        "hi": "इस चैट के लिए किताब चुनें",
    },
    "pause": {
        "en": "No messages for a week, or /pause 3 for three days",
        "kn": "ಒಂದು ವಾರ ಸಂದೇಶ ಬೇಡ, ಅಥವಾ ಮೂರು ದಿನಕ್ಕೆ /pause 3",
        "hi": "एक हफ़्ते तक मैसेज नहीं, या तीन दिन के लिए /pause 3",
    },
    "resume": {
        "en": "Start the messages again",
        "kn": "ಸಂದೇಶಗಳನ್ನು ಮತ್ತೆ ಶುರು ಮಾಡಿ",
        "hi": "मैसेज फिर से शुरू करें",
    },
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
    r"|^\W*(?:अब|यहाँ|यहां) तक क्या(?: क्या)? हुआ\W*$",
    re.IGNORECASE,
)
_HELP = {
    "en": "Ask about your book, by typing or by voice. Say “I have ten minutes” for a plan. Any"
    " other words are kept as your thought about the book.",
    "kn": "ನಿಮ್ಮ ಪುಸ್ತಕದ ಬಗ್ಗೆ ಬರೆದು ಅಥವಾ ಮಾತನಾಡಿ ಕೇಳಿ. ಓದುವ ಯೋಜನೆಗೆ “ನನಗೆ ಹತ್ತು ನಿಮಿಷ ಇದೆ” ಎಂದು ಹೇಳಿ."
    " ಬೇರೆ ಮಾತುಗಳನ್ನು ಪುಸ್ತಕದ ಬಗ್ಗೆ ನಿಮ್ಮ ಅನಿಸಿಕೆ ಎಂದು ಇಟ್ಟುಕೊಳ್ಳುತ್ತೇನೆ.",
    "hi": "अपनी किताब के बारे में लिखकर या बोलकर पूछिए। पढ़ने की योजना के लिए “मेरे पास दस मिनट हैं” कहिए।"
    " बाकी बातें किताब पर आपके विचार के रूप में रखी जाती हैं।",
}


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


def language_of(text: str, usual: str) -> str:
    """The script of the reply decides. Latin letters can be any of the three languages."""
    if re.search(r"[\u0c80-\u0cff]", text):
        return "kn"
    if re.search(r"[\u0900-\u097f]", text):
        return "hi"
    return usual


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
    if way == "recap":
        recap = await make_recap(db, sarvam, reader_id, book_id, language)
        return {"kind": way, "text": recap_text(recap), "recap": recap}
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
