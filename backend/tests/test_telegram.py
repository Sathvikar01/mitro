"""How Mitro talks to the Bot API: buttons, long texts, waits and refusals."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from typing import Any

import httpx
import psycopg
import pytest
from conftest import (
    STORY,
    FakeSarvam,
    FakeTelegram,
    Reader,
    chat_id,
    due,
    link,
    next_day,
    press,
    run_tick,
    update,
)
from pydantic import SecretStr
from test_companion import brief, send

from mitro.companion.replies import CHAT_ONLY, COMMANDS, choose_way
from mitro.companion.telegram import Telegram, TelegramError, split_text
from mitro.config import Settings
from mitro.languages import CODES
from scripts import run_telegram


def refusal(status: int, words: str = "no", **more: Any) -> httpx.Response:
    return httpx.Response(status, json={"ok": False, "description": words, **more})


def methods(telegram: FakeTelegram) -> list[str]:
    return [method for method, _ in telegram.calls]


def test_a_press_does_what_the_typed_command_does(reader: Reader, telegram: FakeTelegram) -> None:
    chat = chat_id()
    link(reader, chat)
    telegram.calls.clear()
    press(reader, chat, "/help")
    assert methods(telegram) == ["answerCallbackQuery", "sendMessage"]
    assert "Ask about your book" in telegram.text


def test_an_old_press_still_does_its_work(reader: Reader, telegram: FakeTelegram) -> None:
    chat = chat_id()
    link(reader, chat)
    old = "Bad Request: query is too old and response timeout expired or query ID is invalid"
    telegram.replies["answerCallbackQuery"] = [refusal(400, old)]
    assert press(reader, chat, "/help") == 200
    assert "Ask about your book" in telegram.text


def test_a_press_in_a_strange_chat_does_nothing(reader: Reader, telegram: FakeTelegram) -> None:
    press(reader, chat_id(), "/help")
    assert "to link this chat" in telegram.text


@pytest.mark.parametrize(("wait", "sent", "naps"), [(2, 1, [2]), (600, 0, [])])
def test_a_short_wait_of_telegram_is_obeyed_and_a_long_one_is_left(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any,
    monkeypatch: pytest.MonkeyPatch, wait: int, sent: int, naps: list[int],
) -> None:  # fmt: skip
    link(reader, chat_id())
    due(sql, reader)
    slept: list[float] = []

    async def nap(seconds: float) -> None:
        slept.append(seconds)

    sarvam.chat = [brief()]
    telegram.replies["sendVoice"] = [refusal(429, parameters={"retry_after": wait})]
    monkeypatch.setattr("mitro.companion.telegram.asyncio.sleep", nap)
    assert run_tick(reader)["sent"] == sent
    assert slept == naps
    assert run_tick(reader)["sent"] == 1 - sent  # The next run of the schedule sends it, once.


def test_a_reader_who_refuses_voice_gets_the_text(
    reader: Reader,
    sarvam: FakeSarvam,
    telegram: FakeTelegram,
    book: str,
    sql: Any,
) -> None:
    link(reader, chat_id())
    due(sql, reader)
    sarvam.chat = [brief()]
    telegram.replies["sendVoice"] = [refusal(400, "Bad Request: VOICE_MESSAGES_FORBIDDEN")]
    assert run_tick(reader) == {"sent": 1, "failed": 0}
    assert telegram.sent[-1][0] == "sendMessage" and "The Lamp of Hampi" in telegram.text
    assert telegram.buttons["Continue reading"].endswith(f"/read/{book}")


def test_typing_is_shown_only_while_mitro_works(
    reader: Reader,
    telegram: FakeTelegram,
    book: str,
) -> None:
    chat = chat_id()
    link(reader, chat)
    telegram.calls.clear()
    update(reader, chat, text="The lamp makes me think of home")
    assert methods(telegram)[-1] == "sendMessage" and "sendChatAction" in methods(telegram)


def test_a_long_text_is_cut_between_paragraphs() -> None:
    parts = [f"{n}. " + "The lamp was dark. " * 40 for n in range(12)]
    pieces = split_text("\n\n".join(parts), 4096)
    assert len(pieces) == 3 and all(len(p) <= 4096 for p in pieces)
    assert all(re.match(r"\d+\. The lamp", p) for p in pieces)
    assert [len(p) for p in split_text("x" * 9000, 4096)] == [4096, 4096, 808]
    assert split_text("A short line.", 4096) == ["A short line."]
    words = split_text("One two three. Four five six.", 20)
    assert words == ["One two three.", "Four five six."]


def test_a_text_that_stopped_half_way_is_not_sent_again() -> None:
    fake = FakeTelegram()

    async def run() -> TelegramError:
        http = httpx.AsyncClient(transport=httpx.MockTransport(fake), base_url="https://t.test")
        bot = Telegram(Settings(_env_file=None, telegram_bot_token=SecretStr("1:x")), http)
        ok = httpx.Response(200, json={"ok": True, "result": {}})
        fake.replies["sendMessage"] = [ok, refusal(400)]
        with pytest.raises(TelegramError) as caught:
            await bot.send_text(1, "word " * 1000)
        return caught.value

    error = asyncio.run(run())
    assert (error.code, error.sure) == ("http_400", False)


def test_the_menu_obeys_the_rules_of_telegram_and_each_command_works() -> None:
    for name, words in COMMANDS.items():
        assert re.fullmatch(r"[a-z0-9_]{1,32}", name)
        assert tuple(words) == CODES
        assert all(1 <= len(text) <= 256 for text in words.values())
        assert name in ("help", *CHAT_ONLY) or choose_way(f"/{name}") != "help"


# The book of the chat ---------------------------------------------------------------------


@pytest.fixture
def second(reader: Reader, book: str) -> str:
    """Another book, read after the first one. The same story twice would be the same book."""
    other = reader.import_story(STORY.replace("Hampi", "Badami").replace("green", "blue"))
    reader.read_to(other, "brass lamp")
    return other


def reflections(reader: Reader) -> list[tuple[str, str]]:
    kept = reader.ok("GET", "/history")["reflections"]
    return [(row["book_id"], row["payload"]["text"]) for row in kept]


def test_the_reader_chooses_the_book_of_the_chat(
    reader: Reader, telegram: FakeTelegram, book: str, second: str
) -> None:
    chat = chat_id()
    link(reader, chat)
    update(reader, chat, text="/books")
    assert telegram.buttons == {
        "✓ The Lamp of Badami": f"/book {second}",
        "The Lamp of Hampi": f"/book {book}",
    }
    press(reader, chat, f"/book {book}")
    assert telegram.text.startswith("This chat is now about The Lamp of Hampi")
    assert telegram.buttons["Continue reading"].endswith(f"/read/{book}")
    update(reader, chat, text="The lamp makes me think of home")
    # To read another book ends the choice. To read the chosen one does not.
    reader.read_to(book, "three mangoes")
    update(reader, chat, text="The mangoes are for the ferryman")
    reader.read_to(second, "torn letter")
    update(reader, chat, text="Blue ink is a sign")
    assert sorted(reflections(reader)) == sorted([
        (book, "The lamp makes me think of home"),
        (book, "The mangoes are for the ferryman"),
        (second, "Blue ink is a sign"),
    ])  # fmt: skip


def test_the_message_of_the_day_is_about_the_chosen_book(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, second: str, sql: Any
) -> None:
    chat = chat_id()
    link(reader, chat)
    press(reader, chat, f"/book {book}")
    due(sql, reader)
    sql("update telegram_links set chosen_at = now() - interval '1 day' where reader_id = %s",
        reader.id)  # fmt: skip
    sql("update reading_progress set updated_at = now() - interval '2 days'"
        " where reader_id = %s and book_id = %s", reader.id, book)  # fmt: skip
    sql("update reading_progress set updated_at = now() - interval '26 hours'"
        " where reader_id = %s and book_id = %s", reader.id, second)  # fmt: skip
    sarvam.chat = [brief()]
    assert run_tick(reader)["sent"] == 1
    assert "The Lamp of Hampi" in telegram.text
    assert telegram.buttons["Continue reading"].endswith(f"/read/{book}")


def test_a_reader_can_talk_about_a_finished_book(
    reader: Reader, telegram: FakeTelegram, book: str
) -> None:
    chat = chat_id()
    link(reader, chat)
    reader.read_to(book, "twenty years at sea")
    update(reader, chat, text="I did not expect the grandfather")
    assert reflections(reader) == [(book, "I did not expect the grandfather")]


def test_words_after_a_message_are_about_the_book_of_the_message(
    reader: Reader, telegram: FakeTelegram, book: str, second: str, sql: Any
) -> None:
    chat = chat_id()
    link(reader, chat)
    reader.read_to(book, "twenty years at sea")
    press(reader, chat, f"/book {book}")
    next_day(sql, reader)
    # The finished book is old news, so the message is about the open one.
    sql("update reading_progress set completed_at = completed_at - interval '9 days'"
        " where reader_id = %s", reader.id)  # fmt: skip
    next_day(sql, reader, 2)
    assert run_tick(reader)["sent"] == 1 and "The Lamp of Badami" in telegram.text
    update(reader, chat, text="The parrot knows more than it says")
    assert reflections(reader) == [(second, "The parrot knows more than it says")]


def test_no_book_of_someone_else_can_be_chosen(
    reader: Reader,
    telegram: FakeTelegram,
    book: str,
    new_reader: Callable[[], Reader],
    database_url: str,
) -> None:
    other = new_reader()
    theirs = other.import_story(STORY.replace("Hampi", "Hidden"))
    chat = chat_id()
    link(reader, chat)
    press(reader, chat, f"/book {theirs}")
    assert "Hidden" not in telegram.text and telegram.buttons == {}
    update(reader, chat, text="/books")
    assert list(telegram.buttons) == ["✓ The Lamp of Hampi"]
    # The same without the API. And the chat itself cannot be moved.
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("set role authenticated")
        conn.execute("select set_config('request.jwt.claim.sub', %s, false)", (str(reader.id),))
        for change, value in (("book_id", theirs), ("chat_id", 5)):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(f"update telegram_links set {change} = %s", (value,))
        conn.execute("update telegram_links set book_id = %s", (book,))


def test_deleted_history_forgets_the_book_of_the_chat_and_of_the_messages(
    reader: Reader, telegram: FakeTelegram, book: str, second: str, sql: Any
) -> None:
    chat = chat_id()
    link(reader, chat)
    press(reader, chat, f"/book {book}")
    next_day(sql, reader, 3)
    run_tick(reader)
    sql("update deliveries set about = %s where reader_id = %s", f"{book}:2", reader.id)
    query = "select l.book_id, d.about, d.kind from telegram_links l join deliveries d"
    query += " using (reader_id) where l.reader_id = %s"
    reader.ok("DELETE", f"/history?book_id={second}")
    assert str(sql(query, reader.id)[0]["book_id"]) == book
    reader.ok("DELETE", f"/history?book_id={book}")
    assert sql(query, reader.id) == [{"book_id": None, "about": None, "kind": "away"}]
    update(reader, chat, text="/books")
    assert telegram.text.startswith("Open a book in the app first")


def test_books_is_a_command_of_the_chat_only(
    reader: Reader, telegram: FakeTelegram, book: str
) -> None:
    chat = chat_id()
    link(reader, chat)
    update(reader, chat, text="/help")
    assert "/books" in telegram.text
    answer = send(reader, book, "/books")
    assert answer["kind"] == "help" and "/books" not in answer["text"]


def bot(fake: FakeTelegram) -> Telegram:
    settings = Settings(_env_file=None, telegram_bot_token=SecretStr("1:token"))
    http = httpx.AsyncClient(transport=httpx.MockTransport(fake), base_url="https://t.test")
    return Telegram(settings, http)


def test_the_local_bot_takes_each_update_once_and_one_bad_update_does_not_stop_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake, seen = FakeTelegram(), []
    found = [{"update_id": 8}, {"update_id": 9}]
    fake.replies["getUpdates"] = [httpx.Response(200, json={"ok": True, "result": found})]

    async def receive(db: Any, sarvam: Any, telegram: Any, update: dict[str, Any]) -> None:
        seen.append(update["update_id"])
        if update["update_id"] == 8:
            raise ValueError("bad update")

    monkeypatch.setattr(run_telegram, "receive", receive)
    after = asyncio.run(run_telegram.poll(None, None, bot(fake), 7))  # type: ignore[arg-type]
    assert (seen, after) == ([8, 9], 9)
    asked = fake.calls[0][1]
    assert asked["offset"] == 8  # This confirms number 7, so Telegram does not send it again.
    assert asked["allowed_updates"] == ["message", "callback_query"]


@pytest.mark.parametrize(("status", "words"), [(409, "webhook"), (401, "token")])
def test_the_local_bot_stops_when_it_can_never_get_an_update(status: int, words: str) -> None:
    fake = FakeTelegram()
    fake.replies["getUpdates"] = [refusal(status)]
    with pytest.raises(SystemExit, match=words):
        asyncio.run(run_telegram.poll(None, None, bot(fake)))  # type: ignore[arg-type]


def test_the_local_bot_rests_when_telegram_does_not_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, slept = FakeTelegram(), []

    async def nap(seconds: float) -> None:
        slept.append(seconds)

    monkeypatch.setattr(run_telegram.asyncio, "sleep", nap)
    fake.replies["getUpdates"] = [refusal(502)]
    assert asyncio.run(run_telegram.poll(None, None, bot(fake), 5)) == 5  # type: ignore[arg-type]
    assert slept == [run_telegram.REST_SECONDS]
