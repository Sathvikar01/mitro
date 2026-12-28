"""Run the Telegram bot on this computer. It asks Telegram for messages, without a public address.

    1. Put TELEGRAM_BOT_TOKEN, TELEGRAM_BOT_NAME, TELEGRAM_WEBHOOK_SECRET and CRON_SECRET in .env.
       The last two are any long random texts.
    2. python -m mitro                    # the API, in one window
    3. python -m scripts.run_telegram     # this script, in a second one
    4. Open Settings in the local web app and choose "Connect Telegram".

It uses the database of .env. Each minute it also sends the messages that are due, to every reader
who linked a chat. It stops with Ctrl+C. It refuses to run while the live app has the webhook of
the same bot, because Telegram gives each update to one place only.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging

import httpx

from mitro.ai.sarvam import SarvamClient
from mitro.companion.telegram import Telegram, TelegramError, receive, tick
from mitro.config import get_settings
from mitro.db import Database
from scripts.setup_telegram import send_menu

log = logging.getLogger("mitro.bot")
TICK_SECONDS = 60
REST_SECONDS = 5  # After a failure, so that a broken network makes no storm of calls.
FATAL = {
    "http_401": "Telegram does not know this token. Look at TELEGRAM_BOT_TOKEN in .env.",
    "http_409": "Another program takes the updates of this bot: a webhook (stop it with"
    " `python -m scripts.setup_telegram stop`) or a second copy of this script.",
}


async def poll(db: Database, sarvam: SarvamClient, telegram: Telegram, after: int = 0) -> int:
    """One round. It returns the number of the last update, for the next round."""
    try:
        updates = await telegram.updates(after)
    except TelegramError as error:
        if error.code in FATAL:
            raise SystemExit(FATAL[error.code]) from None
        log.warning("Telegram did not answer: %s", error.code)
        await asyncio.sleep(REST_SECONDS)
        return after
    for update in updates:
        number = update.get("update_id") if isinstance(update, dict) else None
        if not isinstance(number, int):
            log.warning("Telegram sent an update without an ID")
            continue
        after = max(after, number)
        try:
            await receive(db, sarvam, telegram, update)
        except Exception:  # One bad update must not stop the bot.
            log.exception("an update failed")
    return after


async def send_due(db: Database, sarvam: SarvamClient, telegram: Telegram) -> None:
    while True:
        try:
            counts = await tick(db, sarvam, telegram)
            if any(counts.values()):
                log.info("messages: %s", counts)
        except Exception:
            log.exception("the messages of this minute failed")
        await asyncio.sleep(TICK_SECONDS)


async def main() -> None:
    settings = get_settings()
    db, sarvam, telegram = (
        Database(settings.database_url.get_secret_value()),
        SarvamClient(settings),
        Telegram(settings),
    )
    if not telegram.available:
        raise SystemExit(__doc__)
    await db.pool.open()
    sending = None
    try:
        after = await poll(db, sarvam, telegram)  # First: it stops here if the bot is busy.
        token = settings.telegram_bot_token.get_secret_value()
        with httpx.Client(base_url=f"https://api.telegram.org/bot{token}") as bot:
            send_menu(bot)
        log.info("The bot runs: https://t.me/%s", settings.telegram_bot_name)
        sending = asyncio.create_task(send_due(db, sarvam, telegram))
        while True:
            after = await poll(db, sarvam, telegram, after)
    finally:
        if sending:
            sending.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await sending
        await telegram.close()
        await sarvam.close()
        await db.pool.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    # HTTPX logs the request URL at INFO, and Telegram puts the bot token in the URL.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    with contextlib.suppress(KeyboardInterrupt):
        # psycopg cannot use the default loop of Windows.
        asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
