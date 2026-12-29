"""Turn on the daily Telegram messages. It needs a bot of your own, from @BotFather.

    1. Put TELEGRAM_BOT_TOKEN=... in .env (git ignores it).
    2. python -m scripts.setup_telegram secrets    # reads the bot name, stores 4 Vercel variables
    3. vercel deploy --prod                        # the API reads them only after a deployment
    4. python -m scripts.setup_telegram start      # the webhook, the menu, a call every 15 minutes
       python -m scripts.setup_telegram stop       # takes both away again

The same call lets Mitro read the words of readers who left. Without a bot, install only the call:

    python -m scripts.setup_telegram schedule-secret   # stores CRON_SECRET, then deploy
    python -m scripts.setup_telegram schedule          # the call every 15 minutes
    python -m scripts.setup_telegram unschedule        # takes it away again

To try the bot on your own computer, without Vercel: scripts/run_telegram.py.

No secret is printed. A reader still gets a message only after they linked their own chat.
"""

from __future__ import annotations

import secrets
import shutil
import subprocess
import sys
from pathlib import Path

import httpx
import psycopg

from mitro.companion.replies import COMMANDS
from mitro.companion.telegram import UPDATE_KINDS
from mitro.languages import CODES

ROOT = Path(__file__).resolve().parents[2]
ENV = ROOT / ".env"
JOB = "companion-tick"
CALL = """
select net.http_post(
  url := '{url}/api/v1/companion/tick',
  headers := jsonb_build_object('authorization', 'Bearer ' ||
    (select decrypted_secret from vault.decrypted_secrets where name = 'companion_cron')),
  timeout_milliseconds := 150000)
"""


def main(action: str, url: str) -> None:
    env = dict(line.split("=", 1) for line in ENV.read_text().splitlines() if "=" in line)
    if action == "schedule-secret":
        _store({"CRON_SECRET": secrets.token_urlsafe(32)})
        print("Stored. Deploy now, then run: schedule")
        return
    if action in ("schedule", "unschedule"):
        with psycopg.connect(env["ADMIN_DATABASE_URL"], autocommit=True) as conn:
            schedule(conn, env, url) if action == "schedule" else unschedule(conn)
        print("Done.")
        return
    bot = httpx.Client(base_url=f"https://api.telegram.org/bot{env['TELEGRAM_BOT_TOKEN']}")
    if action == "secrets":
        name = _call(bot, "getMe")["username"]
        new = {
            "TELEGRAM_BOT_NAME": name,
            "TELEGRAM_WEBHOOK_SECRET": secrets.token_urlsafe(32),
            "CRON_SECRET": secrets.token_urlsafe(32),
        }
        _store(new)
        _to_vercel("TELEGRAM_BOT_TOKEN", env["TELEGRAM_BOT_TOKEN"])
        print(f"Stored for the bot {name}. Deploy now, then run: start")
        return
    with psycopg.connect(env["ADMIN_DATABASE_URL"], autocommit=True) as conn:
        if action == "stop":
            unschedule(conn)
            _call(bot, "deleteWebhook")
            print("Stopped. No message is sent, and no words are read while a reader is away.")
            return
        schedule(conn, env, url)
    _call(
        bot,
        "setWebhook",
        url=f"{url}/api/v1/telegram/webhook",
        secret_token=env["TELEGRAM_WEBHOOK_SECRET"],
        allowed_updates=UPDATE_KINDS,
        drop_pending_updates=True,
    )
    send_menu(bot)
    print("Started. Link your own chat in Settings to try it.")


def schedule(conn: psycopg.Connection, env: dict[str, str], url: str) -> None:
    conn.execute("create extension if not exists pg_cron")
    conn.execute("create extension if not exists pg_net")
    conn.execute("delete from vault.secrets where name = 'companion_cron'")
    conn.execute("select vault.create_secret(%s, 'companion_cron')", (env["CRON_SECRET"],))
    conn.execute("select cron.schedule(%s, '*/15 * * * *', %s)", (JOB, CALL.format(url=url)))


def unschedule(conn: psycopg.Connection) -> None:
    conn.execute("select cron.unschedule(jobid) from cron.job where jobname = %s", (JOB,))


def _store(new: dict[str, str]) -> None:
    kept = [x for x in ENV.read_text().splitlines() if x.split("=", 1)[0] not in new]
    ENV.write_text("\n".join([*kept, *(f"{k}={v}" for k, v in new.items())]) + "\n")
    for key, value in new.items():
        _to_vercel(key, value)


def send_menu(bot: httpx.Client) -> None:
    for language in CODES:
        menu = [{"command": name, "description": w[language]} for name, w in COMMANDS.items()]
        # Without a language, the menu is for every reader who has another one.
        only = {} if language == "en" else {"language_code": language}
        _call(bot, "setMyCommands", commands=menu, **only)


def _call(bot: httpx.Client, method: str, **body: object) -> dict[str, str]:
    try:
        answer = bot.post(f"/{method}", json=body).json()
    except httpx.HTTPError:
        raise SystemExit(f"Telegram did not answer to {method}.") from None  # The URL is secret.
    if not answer.get("ok"):
        raise SystemExit(f"Telegram refused {method}: {answer.get('description')}")
    return answer["result"] if isinstance(answer["result"], dict) else {}


def _to_vercel(key: str, value: str) -> None:
    command = shutil.which("vercel")
    if command is None:
        raise SystemExit("The Vercel CLI is not installed.")
    done = subprocess.run(
        [command, "env", "add", key, "production", "--force"],
        input=value, text=True, capture_output=True, cwd=ROOT, check=False,
    )  # fmt: skip
    if done.returncode:
        raise SystemExit(f"Vercel did not store {key}.")


if __name__ == "__main__":
    actions = ("secrets", "start", "stop", "schedule-secret", "schedule", "unschedule")
    if len(sys.argv) < 2 or sys.argv[1] not in actions:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "https://mitro-reads.vercel.app")
