"""One reader for the small checks that give a verdict on each line of a list."""

from __future__ import annotations

import re
from collections.abc import Sequence

from mitro.ai.prompts import load
from mitro.ai.sarvam import CallLog, SarvamClient, SarvamError


async def ask(
    sarvam: SarvamClient,
    log: CallLog,
    *,
    prompt: str,
    items: str,
    letter: str,
    count: int,
    words: Sequence[str],
    max_tokens: int,
) -> list[str | None]:
    """The verdict of each item, in order. None: the reply has two different ones for it.

    A reply without a line for each item is no judgement, so it is asked again one time. After that
    the check failed, like a service that does not answer. It never means yes or no.
    """
    messages = [{"role": "system", "content": load(prompt)}, {"role": "user", "content": items}]
    for _ in range(2):
        reply = await sarvam.chat(messages, log, prompt_version=prompt, max_tokens=max_tokens)
        found = read(reply, letter, count, words)
        if len(found) == count:
            return [found[i] for i in range(count)]
        log.rows[-1].update(status="invalid_output", error_code="no_verdict")
    raise SarvamError("chat", "no_verdict")


def read(reply: str, letter: str, count: int, words: Sequence[str]) -> dict[int, str | None]:
    """The verdict stands alone behind the last bar of a line."""
    line = rf"^\W*([{letter}X])(\d{{1,2}})\b.*\|[^\w|]*({'|'.join(words)})[^\w|]*$"
    lines = re.findall(line, reply, re.MULTILINE)
    # The model sometimes copies the X of the example. Lines with the right letter come first.
    right = [row for row in lines if row[0] == letter] or lines
    found: dict[int, str | None] = {}
    for _, number, verdict in right:
        place = int(number) - 1
        if 0 <= place < count:
            found[place] = verdict if found.get(place, verdict) == verdict else None
    return found
