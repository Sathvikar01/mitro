"""Mistakes that the audit of December 2026 found in the companion."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from conftest import SUPABASE, FakeSarvam, Reader, reply
from pydantic import SecretStr

from mitro.companion.assembly import spoken_title
from mitro.companion.plan import minutes_in
from mitro.companion.replies import choose_way
from mitro.companion.telegram import Telegram
from mitro.companion.themes import sentences_with
from mitro.config import Settings


@pytest.mark.parametrize(
    ("text", "minutes"),
    [
        # Numbers in words, and hours together with minutes.
        ("I have thirty five minutes", 35),
        ("thirty-five minutes", 35),
        ("I have fifty minutes", 50),
        ("I have fifty-five minutes today", 55),
        ("only twelve minutes", 12),
        ("I have a hundred and twenty minutes", 120),
        ("I have 1 hour 30 minutes", 90),
        ("I have one hour and ten minutes", 70),
        ("I have 2 hours", 120),
        ("I've got two hours tonight", 120),
        ("an hour and a half free today", 90),
        ("I have one and a half hours", 90),
        ("I have 1.5 hours", 90),
        ("I have five hours", 180),
        ("half an hour", 30),
        ("I only have half an hour today", 30),
        ("twenty or thirty minutes", 30),
        ("5-10 minutes", 10),
        ("ಒಂದು ಗಂಟೆ ಹತ್ತು ನಿಮಿಷ ಇದೆ", 70),
        ("एक घंटा तीस मिनट हैं", 90),
        ("छब्बीस मिनट", None),  # Not known. It must not become the 20 at its end.
        # The time of the reader.
        ("ten minutes", 10),
        ("10 min", 10),
        ("Ten minutes, please.", 10),
        ("10 minutes before bed", 10),
        ("I have ten minutes", 10),
        ("I’ve only got ten minutes", 10),
        ("I'm free for 20 minutes", 20),
        ("I can read for about 20 minutes tonight", 20),
        ("I want to read for 15 minutes", 15),
        ("Hi Mitro, I have 10 minutes, what should I read?", 10),
        ("I'm tired today, so just ten minutes", 10),
        ("I only have ten minutes for Leela", 10),
        ("I have about twenty minutes today because my son has a football match", 20),
        ("How far can I get in ten minutes?", 10),
        ("Can you give me a ten minute plan?", 10),
        ("make it 20 minutes instead", 20),
        ("ನನಗೆ ಹತ್ತು ನಿಮಿಷ ಇದೆ", 10),
        ("ಇವತ್ತು ಕೆಲಸ ಜಾಸ್ತಿ, ನನ್ನ ಹತ್ರ ಹತ್ತು ನಿಮಿಷ ಇದೆ", 10),
        ("मेरे पास दस मिनट हैं", 10),
        ("आज काम बहुत था, मेरे पास बस दस मिनट हैं", 10),
        # Thoughts and questions about the book.
        ("I love how Alice waits ten minutes for the Caterpillar", None),
        ("Alice waits ten minutes", None),
        ("Alice only waits ten minutes now", None),
        ("Why did I need 10 minutes to read this page?", None),
        ("How long is ten minutes for Alice?", None),
        ("I waited ten minutes for my father once, like Alice", None),
        ("I read this page for ten minutes and it made me think of home", None),
        ("I loved this chapter. It reminds me of when I have ten minutes alone", None),
        ("“I have ten minutes,” said the King, and I laughed", None),
        ("I have five minutes of memory of my grandmother, and this is her", None),
        ("An hour passed and I still felt sad for her", None),
        ("One hour later I understood the letter", None),
        ("ಮೀರಾ ಹತ್ತು ನಿಮಿಷ ಕಾದಳು", None),
        ("मुझे अच्छा लगा कि एलिस दस मिनट रुकी", None),
        # Hindi and Marathi share "आज". Only in Marathi does it say whose time it is.
        ("आज ऐलिस ने दस मिनट तक इंतज़ार किया और फिर चली गई", None),
        ("आज की कहानी में खरगोश दस मिनट देर से आया", None),
        ("आज माझ्याकडे फक्त दहा मिनिटे आहेत", 10),
        ("फक्त दहा मिनिटे", 10),
        ("ती दहा मिनिटे थांबली आणि मग निघून गेली", None),
    ],
)
def test_only_the_time_of_the_reader_makes_a_plan(text: str, minutes: int | None) -> None:
    assert minutes_in(text) == minutes


def test_a_thought_with_minutes_in_it_is_kept(reader: Reader, sql: Any) -> None:
    book = reader.import_story()
    reader.read_to(book, "torn letter")
    words = "I love how Meera waits ten minutes at the river gate"
    body = {"text": words, "book_id": book, "idempotency_key": uuid.uuid4().hex}
    assert reader.ok("POST", "/companion/replies", json=body)["kind"] == "noted"
    kept = sql("select payload from reader_events where reader_id = %s"
               " and event_type = 'REFLECTION_RECORDED'", reader.id)  # fmt: skip
    assert [row["payload"]["text"] for row in kept] == [words]


@pytest.mark.parametrize("text", ["don't message me", "don’t message me", "Don’t remind me."])
def test_a_phone_keyboard_can_stop_the_messages(text: str) -> None:
    assert choose_way(text) == "paused"


@pytest.mark.parametrize(
    ("title", "spoken"),
    [
        ("Chapter Twenty-One", "Chapter Twenty-One"),
        ("CHAPTER TWENTY ONE", "CHAPTER TWENTY ONE"),
        ("Chapter Twenty-One: The Fall", "The Fall"),
        ("Chapter Thirty-First. The Fall", "The Fall"),
        ("Chapter the First", "Chapter the First"),
        ("Chapter the First: Loomings", "Loomings"),
        ("Chapter Twenty. One Night", "One Night"),
        ("CHAPTER 21 - The Fall", "The Fall"),
    ],
)
def test_a_chapter_number_of_two_words_is_one_number(title: str, spoken: str) -> None:
    assert spoken_title(title) == spoken


@pytest.mark.parametrize(
    ("sentence", "theme"),
    [
        ("I do not know at all what I really am, said the old man.", "identity"),
        ("What is the use of lessons and books to a poor woman like her?", "learning"),
        ("Tell me, what is the good of books when the lamp is out?", "learning"),
    ],
)
def test_the_letters_let_every_cue_through(sentence: str, theme: str) -> None:
    assert sentences_with(sentence) == {theme: sentence}


# Telegram -------------------------------------------------------------------------------


@pytest.fixture
def sent(reader: Reader) -> Iterator[list[str]]:
    """What the bot sends. The other end is mocked."""
    out: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, content=b"OggS-voice")
        if request.url.path.endswith("/getFile"):
            return httpx.Response(200, json={"ok": True, "result": {"file_path": "voice/f.oga"}})
        if request.url.path.endswith("/sendMessage"):
            out.append(request.content.decode("utf-8", "ignore"))
        return httpx.Response(200, json={"ok": True, "result": {}})

    settings = Settings(
        _env_file=None,
        supabase_url=SUPABASE,
        telegram_bot_token=SecretStr("1:token"),
        telegram_webhook_secret=SecretStr("hook"),
        telegram_bot_name="mitro_bot",
    )
    http = httpx.AsyncClient(
        transport=httpx.MockTransport(answer), base_url="https://api.telegram.org"
    )
    state = reader.client.app.state
    state.telegram, state.settings = Telegram(settings, http), settings
    yield out


def write(reader: Reader, chat: int, **message: Any) -> None:
    body = {
        "update_id": uuid.uuid4().int % 2**52,
        "message": {"chat": {"id": chat, "type": "private"}, **message},
    }
    headers = {"x-telegram-bot-api-secret-token": "hook"}
    assert reader.client.post("/api/v1/telegram/webhook", json=body, headers=headers).is_success


def open_link(reader: Reader, chat: int) -> None:
    url = reader.ok("POST", "/companion/telegram/link")["url"]
    write(reader, chat, text=f"/start {url.split('start=')[1]}")


def linked_chat(reader: Reader) -> int:
    chat = uuid.uuid4().int % 2**40
    open_link(reader, chat)
    write(reader, chat, text="/yes")
    assert reader.ok("GET", "/companion/settings")["push_enabled"]
    return chat


@pytest.mark.parametrize("words", ["stop", "don’t message me", "/STOP"])
def test_a_stop_needs_no_open_book(reader: Reader, sent: list[str], words: str) -> None:
    chat = linked_chat(reader)
    write(reader, chat, text="Why was the lamp lit?")
    assert "Open a book in the app first" in sent[-1]
    write(reader, chat, text=words)
    assert "Open a book" not in sent[-1]
    assert not reader.ok("GET", "/companion/settings")["push_enabled"]


def test_a_new_code_forgets_the_chat_of_the_old_one(
    reader: Reader, sent: list[str], sql: Any
) -> None:
    old = uuid.uuid4().int % 2**40
    open_link(reader, old)
    sql("update telegram_codes set expires_at = now() - interval '1 second'"
        " where reader_id = %s", reader.id)  # fmt: skip
    reader.ok("POST", "/companion/telegram/link")  # Nobody opened this one yet.
    write(reader, old, text="/yes")
    state = reader.ok("GET", "/companion/settings")
    assert not state["telegram"]["linked"] and not state["push_enabled"]


def test_a_long_spoken_question_stays_whole(
    reader: Reader, sarvam: FakeSarvam, sent: list[str], sql: Any
) -> None:
    chat = linked_chat(reader)
    reader.read_to(reader.import_story(), "torn letter")
    spoken = "Why was the lamp under the letter, " + "and who put it there, " * 28 + "Meera?"
    assert 600 < len(spoken) < 2000
    sarvam.transcript, sarvam.transcript_language = spoken, "en-IN"
    sarvam.chat = [reply("The passages do not say it.", status="not_in_text")]
    write(reader, chat, voice={"file_id": "f", "duration": 29, "mime_type": "audio/ogg"})
    rows = sql("select event_type, payload from reader_events where reader_id = %s", reader.id)
    assert "TRANSCRIPT_CORRECTED" not in [row["event_type"] for row in rows]
    asked = [r["payload"]["question"] for r in rows if r["event_type"] == "QUESTION_ASKED"]
    assert asked == [spoken]
