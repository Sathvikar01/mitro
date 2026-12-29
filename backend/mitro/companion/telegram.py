"""Telegram: link a chat, send the briefing as a voice message, answer what the reader sends.

A chat gets a message only after its reader made a code in the app and sent it from that chat.
Text from an unknown chat is never stored and gets one fixed line. The token never leaves this
module: errors of the HTTP client hold the address, so they are not logged.

A button either opens an address or sends a command, as if the reader had typed it. So a press and
a typed word take the same way.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import json
import logging
import re
import secrets
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid5

import httpx

from mitro.ai import speech
from mitro.ai.sarvam import SarvamClient
from mitro.companion import replies
from mitro.companion import settings as prefs
from mitro.companion.briefing import (
    Day,
    find_briefing,
    get_day,
    is_hidden,
    make_briefing,
    speak_briefing,
    spoken_text,
)
from mitro.companion.habits import streak_warning
from mitro.companion.messages import Button, open_button, story_button, write_message
from mitro.companion.replies import ORDERS, choose_way, obey, reply
from mitro.config import Settings
from mitro.db import Connection, Database
from mitro.errors import ApiError
from mitro.languages import texts
from mitro.reading.books import get_book

log = logging.getLogger(__name__)
# At INFO, httpx logs each address, and an address of Telegram holds the bot token.
logging.getLogger("httpx").setLevel(logging.WARNING)
CODE_MINUTES = 10
MAX_VOICE_BYTES = 3 * 1024 * 1024
# The limits of Telegram: core.telegram.org/bots/api
MAX_TEXT, MAX_CAPTION, MAX_BUTTON_BYTES = 4096, 1024, 64
MAX_WAIT_SECONDS = 5  # A longer wait is for the next run of the schedule, not for this request.
MAX_BOOKS, TITLE_CHARS = 8, 60  # What fits on the screen of a phone.
TYPING_SECONDS = 4.5  # Telegram shows "typing" for five seconds.
POLL_SECONDS = 10  # How long Telegram holds an empty answer. The HTTP client waits 20.
UPDATE_KINDS = ["message", "callback_query"]  # The second one is a press of a button.
_ID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
_KEYS = UUID("5e5e1a7e-0000-4000-8000-0000000be11e")

_TEXT = {name: texts(f"chat.{name}") for name in ("linked", "no_book", "books", "chosen")}
UNKNOWN_CHAT = "Open Mitro, go to Settings and choose Telegram to link this chat."
_ASK = texts("chat.ask")
TAKEN = "This chat is linked to another Mitro account. Send /stop first, then open the link."
BAD_CODE = "This link is old or was used before. Make a new one in Settings of Mitro."
ENDED = "This chat is not linked any more. You get no messages."


def ask_text(account: str, phone: str) -> str:
    """The reader is not known yet. `phone` is the language of their Telegram, which Telegram sends.
    Many readers in India keep it in English, so Kannada and Hindi always stand there too."""
    codes = dict.fromkeys(("en", "kn", "hi", phone.split("-")[0].lower()))
    return "\n\n".join(_ASK[code].format(account=account) for code in codes if code in _ASK)


class TelegramError(Exception):
    """`sure` means that nothing was sent, so the message may be tried again."""

    def __init__(self, code: str, *, sure: bool) -> None:
        super().__init__(code)
        self.code = code
        self.sure = sure


class Telegram:
    def __init__(self, settings: Settings, http: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self._token = settings.telegram_bot_token.get_secret_value()
        # `retries` is only for a connection that did not open, so no message can go out twice.
        self.http = http or httpx.AsyncClient(
            base_url="https://api.telegram.org",
            timeout=httpx.Timeout(20, connect=5),
            transport=httpx.AsyncHTTPTransport(retries=2),
        )

    @property
    def available(self) -> bool:
        return bool(
            self._token
            and self.settings.telegram_bot_name
            and self.settings.telegram_webhook_secret.get_secret_value()
        )

    async def close(self) -> None:
        await self.http.aclose()

    def is_from_telegram(self, header: str | None) -> bool:
        secret = self.settings.telegram_webhook_secret.get_secret_value()
        return bool(secret) and hmac.compare_digest((header or "").encode(), secret.encode())

    async def send_text(self, chat: int, text: str, buttons: Sequence[Button] = ()) -> None:
        """A long text goes out in several messages. The buttons stand under the last one."""
        parts = split_text(text, MAX_TEXT)
        for number, part in enumerate(parts, start=1):
            body = {"chat_id": chat, "text": part, "link_preview_options": {"is_disabled": True}}
            try:
                await self._call(
                    "sendMessage", {**body, **_keyboard(buttons if number == len(parts) else ())}
                )
            except TelegramError as error:
                # The reader has the first part. To send all again would repeat it.
                raise TelegramError(error.code, sure=error.sure and number == 1) from None

    async def send_voice(
        self, chat: int, audio: bytes, text: str, buttons: Sequence[Button] = ()
    ) -> None:
        """A reader can refuse voice messages in Telegram. Then the text comes without the sound."""
        if len(text) > MAX_CAPTION:
            return await self.send_text(chat, text, buttons)
        body = {"chat_id": str(chat), "caption": text, **_keyboard(buttons)}
        files = {"voice": ("briefing.mp3", audio, "audio/mpeg")}
        try:
            await self._call("sendVoice", body, files=files)
        except TelegramError as error:
            if error.code != "voice_forbidden":
                raise
            await self.send_text(chat, text, buttons)

    async def answer_press(self, press_id: str) -> None:
        """Stops the spinner on a button. Telegram refuses it when the press is old. The work that
        the reader asked for goes on all the same."""
        with contextlib.suppress(TelegramError):
            await self._call("answerCallbackQuery", {"callback_query_id": press_id})

    @contextlib.asynccontextmanager
    async def typing(self, chat: int) -> AsyncIterator[None]:
        """Shows "typing" while the block runs. A failure of it changes nothing."""

        async def show() -> None:
            while True:
                with contextlib.suppress(TelegramError):
                    await self._call("sendChatAction", {"chat_id": chat, "action": "typing"})
                await asyncio.sleep(TYPING_SECONDS)

        showing = asyncio.create_task(show())
        try:
            yield
        finally:
            showing.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await showing

    async def updates(self, after: int, wait: int = POLL_SECONDS) -> list[dict[str, Any]]:
        """New updates, for a computer that Telegram cannot call. It refuses this (http_409) while
        a webhook is set. To ask for the updates after one number confirms that one."""
        body = {"offset": after + 1, "timeout": wait, "allowed_updates": UPDATE_KINDS}
        found = await self._call("getUpdates", body)
        return found if isinstance(found, list) else []

    async def download(self, file_id: str) -> bytes:
        found = await self._call("getFile", {"file_id": file_id})
        path = str(found.get("file_path") or "") if isinstance(found, dict) else ""
        if not re.fullmatch(r"[\w./-]{3,200}", path) or ".." in path:
            raise TelegramError("bad_file", sure=True)
        try:
            response = await self.http.get(f"/file/bot{self._token}/{path}")
        except httpx.HTTPError:
            raise TelegramError("network", sure=True) from None
        if not response.is_success or len(response.content) > MAX_VOICE_BYTES:
            raise TelegramError("bad_file", sure=True)
        return response.content

    async def _call(
        self, method: str, body: dict[str, Any], files: dict[str, Any] | None = None
    ) -> Any:
        sent = {"data": body, "files": files} if files else {"json": body}
        waited = False
        while True:
            try:
                response = await self.http.post(f"/bot{self._token}/{method}", **sent)
                data = response.json()
            except (httpx.ConnectError, httpx.ConnectTimeout):  # Nothing left this computer.
                raise TelegramError("network", sure=True) from None
            except (httpx.HTTPError, ValueError):
                # Telegram may have the message. To send it again could send it twice.
                raise TelegramError("no_reply", sure=False) from None
            if response.is_success and data.get("ok"):
                return data.get("result")
            wait = (data.get("parameters") or {}).get("retry_after")
            short = isinstance(wait, int) and 0 < wait <= MAX_WAIT_SECONDS
            if waited or response.status_code != 429 or not short:
                break
            waited = True
            await asyncio.sleep(wait)
        code = f"http_{response.status_code}"
        if "VOICE_MESSAGES_FORBIDDEN" in str(data.get("description")):
            code = "voice_forbidden"
        raise TelegramError(code, sure=response.status_code < 500)


def _keyboard(buttons: Sequence[Button]) -> dict[str, Any]:
    if not buttons:
        return {}
    rows = [
        [{"text": words, ("url" if "://" in to else "callback_data"): to}] for words, to in buttons
    ]
    return {"reply_markup": json.dumps({"inline_keyboard": rows})}


def split_text(text: str, most: int) -> list[str]:
    """Pieces that Telegram takes, cut between paragraphs, or else lines, sentences or words."""
    pieces: list[str] = []
    rest = text.strip()
    while len(rest) > most:
        # A cut in the first half would make many small messages.
        places = (rest.rfind(mark, most // 2, most) for mark in ("\n\n", "\n", ". ", " "))
        cut = next((place for place in places if place > 0), most)
        cut += rest.startswith(". ", cut)  # The full stop stays with its sentence.
        pieces.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
    return [*pieces, rest] if rest else pieces


async def make_code(conn: Connection, telegram: Telegram, reader_id: UUID) -> dict[str, Any]:
    if not telegram.available:
        raise ApiError(409, "telegram_unavailable", "Messages are not set up on this server.")
    code = secrets.token_urlsafe(24)
    expires = datetime.now(UTC) + timedelta(minutes=CODE_MINUTES)
    # The old code goes, together with the chat that opened it and did not say /yes.
    await conn.execute("delete from telegram_codes where reader_id = %s", (reader_id,))
    await conn.execute(
        "insert into telegram_codes (reader_id, code_hash, expires_at) values (%s, %s, %s)"
        " on conflict (reader_id) do update set code_hash = excluded.code_hash,"
        " expires_at = excluded.expires_at",
        (reader_id, _hash(code), expires),
    )
    url = f"https://t.me/{telegram.settings.telegram_bot_name}?start={code}"
    return {"url": url, "expires_at": expires}


async def unlink(conn: Connection, reader_id: UUID) -> None:
    await conn.execute("delete from telegram_links where reader_id = %s", (reader_id,))
    await conn.execute("delete from telegram_codes where reader_id = %s", (reader_id,))
    await prefs.update_settings(conn, reader_id, {"push_enabled": False})


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


async def receive(
    db: Database, sarvam: SarvamClient, telegram: Telegram, update: dict[str, Any]
) -> None:
    """One update from the webhook. Telegram repeats an update, so each id counts once."""
    number, message = update.get("update_id"), update.get("message")
    press = update.get("callback_query")
    if isinstance(press, dict) and isinstance(press.get("message"), dict):
        # The message holds the words of Mitro and maybe an old voice. Only the chat counts.
        message = {"chat": press["message"].get("chat"), "text": press.get("data")}
    if not isinstance(number, int) or not isinstance(message, dict):
        return
    chat = message.get("chat")
    if not isinstance(chat, dict) or chat.get("type") != "private":
        return
    chat_id = chat.get("id")
    if not isinstance(chat_id, int):
        return
    async with db.service_tx() as conn:
        if await _value(conn, "select app.telegram_seen(%s) as value", number):
            return
    try:
        if isinstance(press, dict):
            await telegram.answer_press(str(press.get("id")))
        try:
            await _handle(db, sarvam, telegram, chat_id, number, message)
        except ApiError as error:  # For example, the book of an old button is deleted.
            await telegram.send_text(chat_id, str(error))
    except TelegramError as error:
        log.warning("telegram reply failed: %s", error.code)


async def _handle(
    db: Database,
    sarvam: SarvamClient,
    telegram: Telegram,
    chat_id: int,
    number: int,
    message: dict[str, Any],
) -> None:
    text = str(message.get("text") or "").strip()
    text = re.sub(r"^(/\w+)@\w+", r"\1", text)  # A command can name the bot: /stop@mitro_bot.
    if text.lower() == "/stop":
        async with db.service_tx() as conn:
            await conn.execute("select app.telegram_stop(%s)", (chat_id,))
        return await telegram.send_text(chat_id, ENDED)
    if match := re.fullmatch(r"/start ([\w-]{10,64})", text):
        async with db.service_tx() as conn:
            account = await _value(
                conn, "select app.telegram_open(%s, %s) as value", _hash(match[1]), chat_id
            )
        if account is None:
            return await telegram.send_text(chat_id, BAD_CODE)
        taken = account == "taken"
        phone = str((message.get("from") or {}).get("language_code") or "")
        return await telegram.send_text(chat_id, TAKEN if taken else ask_text(account, phone))
    if text.lower() == "/yes":
        async with db.service_tx() as conn:
            reader = await _value(conn, "select app.telegram_confirm(%s) as value", chat_id)
        if reader is None:
            return await telegram.send_text(chat_id, BAD_CODE)
        async with db.reader_tx(reader) as conn:
            language = (await prefs.get_settings(conn, reader))["answer_language"]
            await prefs.pause(conn, reader, 0)  # A new link is a wish for messages.
        return await telegram.send_text(chat_id, _TEXT["linked"][language])

    async with db.service_tx() as conn:
        reader = await _value(conn, "select app.telegram_reader(%s) as value", chat_id)
    if reader is None:
        return await telegram.send_text(chat_id, UNKNOWN_CHAT)
    if match := re.fullmatch(rf"/books?(?:\s+({_ID}))?", text, re.IGNORECASE):
        chosen = UUID(match[1]) if match[1] else None
        return await _choose_book(db, telegram, chat_id, reader, chosen)
    if (way := choose_way(text)) in ORDERS:
        async with db.reader_tx(reader) as conn:
            order = await obey(conn, reader, way, text, chat=True)
        return await telegram.send_text(chat_id, order["text"])
    async with db.reader_tx(reader) as conn:
        language = (await prefs.get_settings(conn, reader))["answer_language"]
        if about := re.fullmatch(rf"/recap ({_ID})", text):
            # The button of an older message: the book of that message, also a finished one.
            book, text = await get_book(conn, reader, UUID(about[1])), "/recap"
        else:
            book = await prefs.chat_book(conn, reader)
    if book is None:
        if stopped := await replies.stop_messages(db, reader, text):
            return await telegram.send_text(chat_id, stopped)
        return await telegram.send_text(chat_id, _TEXT["no_book"][language])
    link = open_button(telegram.settings.app_url, language, book["id"])

    voice, transcript = message.get("voice"), None
    key = uuid5(_KEYS, f"{chat_id}:{number}").hex
    try:
        async with telegram.typing(chat_id):
            if isinstance(voice, dict):
                heard = await speech.transcribe(
                    db,
                    sarvam,
                    reader,
                    book_id=book["id"],
                    session_id=None,
                    audio=await telegram.download(str(voice.get("file_id"))),
                    mime=str(voice.get("mime_type") or "audio/ogg"),
                    seconds=float(voice.get("duration") or 0),
                    hint=None,
                    key=key,
                )
                text, transcript = heard["transcript"], heard["transcript_event_id"]
            if len(text) < 2:
                return None
            answer = await reply(
                db,
                sarvam,
                reader,
                book["id"],
                text=text[:2000],
                input_mode="voice" if transcript else "text",
                transcript_event_id=transcript,
                key=key,
            )
    except ApiError as error:
        return await telegram.send_text(chat_id, str(error))
    # The reader did not see the transcript before it was used, so it is shown now.
    said = f"“{text}”\n\n" if transcript else ""
    # "This is what I kept from you" is empty without the words themselves.
    notes = [m["note"] for m in answer.get("answer", {}).get("memories", []) if m["note"]]
    whole = "\n\n".join([said + answer["text"], *notes])
    return await telegram.send_text(chat_id, whole, [link])


async def _choose_book(
    db: Database, telegram: Telegram, chat_id: int, reader: UUID, chosen: UUID | None
) -> None:
    """Show the books that the reader started, or take the one that they pressed."""
    async with db.reader_tx(reader) as conn:
        language = (await prefs.get_settings(conn, reader))["answer_language"]
        if chosen:
            await get_book(conn, reader, chosen)  # It refuses a book that is not there any more.
            await prefs.choose_book(conn, reader, chosen)
        books = await prefs.started_books(conn, reader, MAX_BOOKS)
    if not books:
        return await telegram.send_text(chat_id, _TEXT["no_book"][language])
    if books[0]["id"] == chosen:
        text = _TEXT["chosen"][language].format(title=books[0]["title"])
        link = open_button(telegram.settings.app_url, language, chosen)
        return await telegram.send_text(chat_id, text, [link, story_button(language, chosen)])
    buttons = []
    for number, book in enumerate(books):
        title = book["title"]
        title = title if len(title) <= TITLE_CHARS else title[: TITLE_CHARS - 1] + "…"
        buttons.append((title if number else f"✓ {title}", f"/book {book['id']}"))
    return await telegram.send_text(chat_id, _TEXT["books"][language], buttons)


async def _value(conn: Connection, query: str, *params: Any) -> Any:
    row = await (await conn.execute(query, params)).fetchone()
    return row["value"] if row else None


async def tick(
    db: Database, sarvam: SarvamClient, telegram: Telegram, most: int = 10
) -> dict[str, int]:
    """Send the messages that are due. The database hands out each reader and day only once."""
    counts = {"sent": 0, "failed": 0}
    if not telegram.available:
        return counts
    async with db.service_tx() as conn:
        due = await (await conn.execute("select * from app.claim_messages(%s)", (most,))).fetchall()
    for row in due:
        status, code = await _deliver(db, sarvam, telegram, row)
        counts["sent" if status == "sent" else "failed"] += 1
        async with db.service_tx() as conn:
            await conn.execute(
                "select app.finish_message(%s, %s, %s, %s, %s)",
                (row["delivery_id"], status, code, row["kind"], row["about"]),
            )
        if status in ("sent", "unknown") and row.get("book"):
            async with db.reader_tx(row["reader"]) as conn:
                await prefs.follow_message(conn, row["reader"], row["book"])
    return counts


async def _day(conn: Connection, reader: UUID) -> Day | None:
    """Today, for the book that the chat is about. A finished book has no briefing."""
    book = await prefs.chat_book(conn, reader)
    return await get_day(conn, reader, None if book is None or book["finished"] else book["id"])


async def _deliver(
    db: Database, sarvam: SarvamClient, telegram: Telegram, due: dict[str, Any]
) -> tuple[str, str | None]:
    """`due` leaves with the kind and the book of the message that was really sent."""
    reader, chat, app_url = due["reader"], due["chat"], telegram.settings.app_url

    async def stopped() -> bool:
        async with db.service_tx() as conn:
            may = await _value(
                conn, "select app.may_send(%s, %s) as value", due["delivery_id"], chat
            )
        return not may

    try:
        async with db.reader_tx(reader) as conn:
            day = await _day(conn, reader)
            if day and await is_hidden(conn, day):
                return "skipped", "hidden"
            message = await write_message(conn, reader, day, due["kind"], due["about"], app_url)
            # A streak that ends tonight is said under any message of the day.
            warning = await streak_warning(conn, reader)
        if message:
            due.update(kind=message.kind, about=message.about, book=message.book)
            if await stopped():
                return "skipped", "stopped"
            await telegram.send_text(chat, message.text + warning, message.buttons)
            return "sent", None
        if due["kind"] != "briefing" or day is None:
            return "skipped", "changed"
        due["book"] = day.book["id"]
        briefing = await make_briefing(db, sarvam, reader, day.book["id"])
        buttons = [
            open_button(app_url, briefing["language"], briefing["book_id"]),
            story_button(briefing["language"], briefing["book_id"]),
        ]
        text = spoken_text(briefing["parts"]) + warning
        audio: bytes | None = None
        with contextlib.suppress(ApiError):
            audio = await speak_briefing(db, sarvam, reader, briefing["id"])
        if await stopped():
            return "skipped", "stopped"
        async with db.reader_tx(reader) as conn:
            day = await _day(conn, reader)
            now = await find_briefing(conn, day) if day else None
            # The reader corrected a memory, hid the briefing or read on in the last seconds.
            if day is None or now is None or now["id"] != briefing["id"]:
                return "skipped", "changed"
            if await is_hidden(conn, day):
                return "skipped", "hidden"
        if audio is None:
            await telegram.send_text(chat, text, buttons)
        else:
            await telegram.send_voice(chat, audio, text, buttons)
    except TelegramError as error:
        if error.code == "http_403":
            # The reader blocked the bot. That is a clear no.
            async with db.service_tx() as conn:
                await conn.execute("select app.telegram_stop(%s)", (chat,))
            return "skipped", error.code
        return ("failed" if error.sure else "unknown"), error.code
    except ApiError as error:
        return "failed", error.code
    except Exception:
        log.exception("a briefing could not be made")
        return "failed", "internal"
    return "sent", None
