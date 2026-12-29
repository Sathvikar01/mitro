"""The meaning of a word on the page, for a small card beside it.

It is a dictionary and not an answer: the model sees only the passage of the word, so it cannot use
later pages, and nothing about the reader goes in. Nothing is saved except the cost of the call."""

from __future__ import annotations

import re
import time
from typing import Any
from uuid import UUID

from mitro.ai.limits import enforce_limits
from mitro.ai.prompts import WORD_PROMPT, word_system_prompt
from mitro.ai.sarvam import HOLD_WORD, CallLog, SarvamClient, SarvamError
from mitro.ai.validation import InvalidAnswer, check_prose, script_share
from mitro.db import Database
from mitro.errors import ApiError, not_found
from mitro.reading.books import get_book
from mitro.reading.text import utf16_slice

MOST_WORDS = 3
MOST_CHARS = 48
MOST_SAID = 60  # The word in the other language.
MOST_MEANING = 220
AROUND = 400  # Characters of the passage on each side of the word.
MAX_SECONDS = 20
_LINES = re.compile(r"^\W*WORD:\s*(?P<word>.+?)\s*$.*?^\W*MEANING:\s*(?P<meaning>.+)", re.M | re.S)


async def explain_word(
    db: Database,
    sarvam: SarvamClient,
    reader_id: UUID,
    book_id: UUID,
    *,
    passage_id: UUID,
    start_offset: int,
    end_offset: int,
    language: str,
) -> dict[str, Any]:
    log = CallLog(ends_at=time.monotonic() + MAX_SECONDS)
    async with db.reader_tx(reader_id) as conn:
        await get_book(conn, reader_id, book_id)
        row = await (
            await conn.execute(
                "select content from passages where id = %s and book_id = %s", (passage_id, book_id)
            )
        ).fetchone()
        if row is None:
            raise not_found("The selected passage")
        quote = utf16_slice(row["content"], start_offset, end_offset).strip()
        if not quote or len(quote) > MOST_CHARS or len(quote.split()) > MOST_WORDS:
            raise ApiError(422, "not_a_word", "Choose one to three words.")
        await enforce_limits(conn, reader_id, sarvam, log, HOLD_WORD)
    before = utf16_slice(row["content"], 0, start_offset)[-AROUND:]
    after = row["content"][len(utf16_slice(row["content"], 0, end_offset)) :][:AROUND]
    messages = [
        {"role": "system", "content": word_system_prompt(language)},
        {
            "role": "user",
            "content": f"<passage>{before}{quote}{after}</passage>\n<word>{quote}</word>",
        },
    ]
    found = None
    try:
        for _ in range(2):  # A reply in the wrong script or form gets one more try.
            raw = await sarvam.chat(messages, log, prompt_version=WORD_PROMPT, max_tokens=200)
            try:
                found = check_word(raw, language, quote)
                break
            except InvalidAnswer as error:
                log.rows[-1].update(status="invalid_output", error_code=error.code)
    except SarvamError:
        found = None
    finally:
        async with db.reader_tx(reader_id) as conn:
            await log.save(conn, reader_id)
    if found is None:
        raise ApiError(503, "answer_unavailable", "The meaning is not available now. Try again.")
    word, meaning = found
    return {"quote": quote, "word": word, "meaning": meaning, "language": language}


def check_word(raw: str, language: str, quote: str) -> tuple[str, str]:
    lines = _LINES.search(raw)
    if lines is None:
        raise InvalidAnswer("Reply with the two lines WORD and MEANING.", "bad_format")
    word = " ".join(lines["word"].split()).strip(" .।\"'“”")
    if not word or len(word) > MOST_SAID or re.search(r"[<>|]", word):
        raise InvalidAnswer("The WORD line is empty, too long or has marks.", "bad_word")
    if script_share(word, language) < 0.6:
        raise InvalidAnswer("The word is not in the requested script.", "wrong_language")
    # Only the first line is the meaning. A model that says more could tell the story.
    return word, check_prose(lines["meaning"].splitlines()[0], language, MOST_MEANING, [quote])
