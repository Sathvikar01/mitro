"""Telegram: link a chat, send the briefing as a voice message, answer what the reader sends.

A chat gets a message only after its reader made a code in the app and sent it from that chat.
Text from an unknown chat is never stored and gets one fixed line. The token never leaves this
module: errors of the HTTP client hold the address, so they are not logged.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import logging
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid5

import httpx

from mitro.ai import speech
from mitro.ai.sarvam import SarvamClient
from mitro.companion import replies
from mitro.companion import settings as prefs
from mitro.companion.briefing import (
    find_briefing,
    get_day,
    is_hidden,
    make_briefing,
    speak_briefing,
    spoken_text,
)
from mitro.companion.replies import reply
from mitro.config import Settings
from mitro.db import Connection, Database
from mitro.errors import ApiError

log = logging.getLogger(__name__)
# At INFO, httpx logs each address, and an address of Telegram holds the bot token.
logging.getLogger("httpx").setLevel(logging.WARNING)
CODE_MINUTES = 10
MAX_VOICE_BYTES = 3 * 1024 * 1024
_KEYS = UUID("5e5e1a7e-0000-4000-8000-0000000be11e")

_TEXT = {
    "linked": {
        "en": "This chat is linked to Mitro. You get one briefing a day. Send /stop to end.",
        "kn": "ಈ ಚಾಟ್ Mitro ಜೊತೆ ಸೇರಿದೆ. ದಿನಕ್ಕೆ ಒಂದು ಸಾರಾಂಶ ಬರುತ್ತದೆ. ನಿಲ್ಲಿಸಲು /stop ಕಳುಹಿಸಿ.",
        "hi": "यह चैट Mitro से जुड़ गई है। दिन में एक ब्रीफ़िंग आएगी। बंद करने के लिए /stop भेजें।",
    },
    "no_book": {
        "en": "Open a book in the app first. Then I can help you here.",
        "kn": "ಮೊದಲು ಆ್ಯಪ್‌ನಲ್ಲಿ ಒಂದು ಪುಸ್ತಕ ತೆರೆಯಿರಿ. ಆಮೇಲೆ ಇಲ್ಲಿ ಸಹಾಯ ಮಾಡುತ್ತೇನೆ.",
        "hi": "पहले ऐप में कोई किताब खोलिए। फिर मैं यहाँ मदद कर सकती हूँ।",
    },
    "resume": {"en": "Continue reading", "kn": "ಓದು ಮುಂದುವರಿಸಿ", "hi": "पढ़ना जारी रखें"},
}
UNKNOWN_CHAT = "Open Mitro, go to Settings and choose Telegram to link this chat."
ASK = (
    "Connect this chat to the Mitro account {account}? What you write here is then saved in"
    " that account. Send /yes only if it is your account.\n\n"
    "ಈ ಚಾಟ್ ಅನ್ನು {account} ಖಾತೆಗೆ ಸೇರಿಸಬೇಕೇ? ಅದು ನಿಮ್ಮ ಖಾತೆಯಾದರೆ ಮಾತ್ರ /yes ಕಳುಹಿಸಿ.\n\n"
    "क्या इस चैट को {account} खाते से जोड़ना है? खाता आपका हो, तभी /yes भेजें।"
)
TAKEN = "This chat is linked to another Mitro account. Send /stop first, then open the link."
BAD_CODE = "This link is old or was used before. Make a new one in Settings of Mitro."
ENDED = "This chat is not linked any more. You get no messages."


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
        self.http = http or httpx.AsyncClient(
            base_url="https://api.telegram.org", timeout=httpx.Timeout(20, connect=5)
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

    async def send_text(self, chat: int, text: str, link: tuple[str, str] | None = None) -> None:
        await self._call("sendMessage", {"chat_id": chat, "text": text[:4000], **_button(link)})

    async def send_voice(self, chat: int, audio: bytes, text: str, link: tuple[str, str]) -> None:
        body = {"chat_id": str(chat), "caption": text[:1000], **_button(link)}
        await self._call("sendVoice", body, files={"voice": ("briefing.mp3", audio, "audio/mpeg")})

    async def download(self, file_id: str) -> bytes:
        found = await self._call("getFile", {"file_id": file_id})
        path = str(found.get("file_path") or "")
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
    ) -> dict[str, Any]:
        sent = {"data": body, "files": files} if files else {"json": body}
        try:
            response = await self.http.post(f"/bot{self._token}/{method}", **sent)
            data = response.json()
        except httpx.ConnectError:
            raise TelegramError("network", sure=True) from None
        except (httpx.HTTPError, ValueError):
            # Telegram may have the message. To send it again could send it twice.
            raise TelegramError("no_reply", sure=False) from None
        if not response.is_success or not data.get("ok"):
            raise TelegramError(f"http_{response.status_code}", sure=response.status_code < 500)
        result = data.get("result")
        return result if isinstance(result, dict) else {}


def _button(link: tuple[str, str] | None) -> dict[str, Any]:
    if link is None:
        return {}
    words, url = link
    return {"reply_markup": json.dumps({"inline_keyboard": [[{"text": words, "url": url}]]})}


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
        await _handle(db, sarvam, telegram, chat_id, number, message)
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
    if match := re.fullmatch(r"/start(?: ([\w-]{10,64}))?", text):
        if not match[1]:
            return await telegram.send_text(chat_id, UNKNOWN_CHAT)
        async with db.service_tx() as conn:
            account = await _value(
                conn, "select app.telegram_open(%s, %s) as value", _hash(match[1]), chat_id
            )
        if account is None:
            return await telegram.send_text(chat_id, BAD_CODE)
        taken = account == "taken"
        return await telegram.send_text(chat_id, TAKEN if taken else ASK.format(account=account))
    if text.lower() == "/yes":
        async with db.service_tx() as conn:
            reader = await _value(conn, "select app.telegram_confirm(%s) as value", chat_id)
        if reader is None:
            return await telegram.send_text(chat_id, BAD_CODE)
        async with db.reader_tx(reader) as conn:
            language = (await prefs.get_settings(conn, reader))["answer_language"]
        return await telegram.send_text(chat_id, _TEXT["linked"][language])

    async with db.service_tx() as conn:
        reader = await _value(conn, "select app.telegram_reader(%s) as value", chat_id)
    if reader is None:
        return await telegram.send_text(chat_id, UNKNOWN_CHAT)
    async with db.reader_tx(reader) as conn:
        language = (await prefs.get_settings(conn, reader))["answer_language"]
        book = await prefs.open_book(conn, reader)
    if book is None:
        if stopped := await replies.stop_messages(db, reader, text):
            return await telegram.send_text(chat_id, stopped)
        return await telegram.send_text(chat_id, _TEXT["no_book"][language])
    link = (_TEXT["resume"][language], f"{telegram.settings.app_url}/read/{book['id']}")

    voice, transcript = message.get("voice"), None
    key = uuid5(_KEYS, f"{chat_id}:{number}").hex
    try:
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
    return await telegram.send_text(chat_id, "\n\n".join([said + answer["text"], *notes]), link)


async def _value(conn: Connection, query: str, *params: Any) -> Any:
    row = await (await conn.execute(query, params)).fetchone()
    return row["value"] if row else None


async def tick(
    db: Database, sarvam: SarvamClient, telegram: Telegram, most: int = 10
) -> dict[str, int]:
    """Send the briefings that are due. The database hands out each reader and day only once."""
    counts = {"sent": 0, "failed": 0}
    if not telegram.available:
        return counts
    async with db.service_tx() as conn:
        due = await (
            await conn.execute("select * from app.claim_deliveries(%s)", (most,))
        ).fetchall()
    for row in due:
        status, code = await _deliver(db, sarvam, telegram, row)
        counts["sent" if status == "sent" else "failed"] += 1
        async with db.service_tx() as conn:
            await conn.execute(
                "select app.finish_delivery(%s, %s, %s)", (row["delivery_id"], status, code)
            )
    return counts


async def _deliver(
    db: Database, sarvam: SarvamClient, telegram: Telegram, due: dict[str, Any]
) -> tuple[str, str | None]:
    reader, chat = due["reader"], due["chat"]

    async def stopped() -> bool:
        async with db.service_tx() as conn:
            may = await _value(
                conn, "select app.may_send(%s, %s) as value", due["delivery_id"], chat
            )
        return not may

    try:
        async with db.reader_tx(reader) as conn:
            day = await get_day(conn, reader, None)
            if day and await is_hidden(conn, day):
                return "skipped", "hidden"
        briefing = await make_briefing(db, sarvam, reader)
        words = _TEXT["resume"][briefing["language"]]
        link = (words, f"{telegram.settings.app_url}/read/{briefing['book_id']}")
        text = spoken_text(briefing["parts"])
        audio: bytes | None = None
        with contextlib.suppress(ApiError):
            audio = await speak_briefing(db, sarvam, reader, briefing["id"])
        if await stopped():
            return "skipped", "stopped"
        async with db.reader_tx(reader) as conn:
            day = await get_day(conn, reader, None)
            now = await find_briefing(conn, day) if day else None
            # The reader corrected a memory, hid the briefing or read on in the last seconds.
            if day is None or now is None or now["id"] != briefing["id"]:
                return "skipped", "changed"
            if await is_hidden(conn, day):
                return "skipped", "hidden"
        if audio is None:
            await telegram.send_text(chat, text, link)
        else:
            await telegram.send_voice(chat, audio, text, link)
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
