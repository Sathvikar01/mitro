"""How Mitro talks to the Bot API: buttons, long texts, waits and refusals."""

from __future__ import annotations

import asyncio
import re
from typing import Any

import httpx
import pytest
from conftest import FakeSarvam, FakeTelegram, Reader, chat_id, due, link, press, run_tick, update
from pydantic import SecretStr
from test_companion import brief

from mitro.companion.replies import COMMANDS, choose_way
from mitro.companion.telegram import Telegram, TelegramError, split_text
from mitro.config import Settings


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
        assert set(words) == {"en", "kn", "hi"}
        assert all(1 <= len(text) <= 256 for text in words.values())
        assert name == "help" or choose_way(f"/{name}") != "help"
