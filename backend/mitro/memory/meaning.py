"""Check that a sentence about the reader says what the reader said.

The gate proves that a quote is real. It cannot see that "The lamp feels like a promise" became
"Sees the lamp as a warning". One small call compares the sentences of a run with the whole words of
the reader. Only a clear yes lets a sentence in. The words of the reader stay in History each time.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from mitro.ai.prompts import MEANING_CHECK_PROMPT, RELATION_PROMPT, TAKE_BACK_PROMPT
from mitro.ai.sarvam import CallLog, SarvamClient
from mitro.ai.verdicts import ask

Verdict = Literal["fair", "changed", "unclear"]
MAX_OUTPUT_TOKENS = 1200  # For sixteen sentences: eight new ones, and those they replace.
MAX_WORDS = 4000  # Of one event, which is all: its end can take its start back.


@dataclass(frozen=True, slots=True)
class Claim:
    text: str
    sources: Sequence[tuple[str, str]]  # The words of the reader, and the words of the book there.
    before: str | None = None  # The memory that the sentence replaces.
    own: bool = False  # The reader wrote the sentence, as "I".


async def check(sarvam: SarvamClient, log: CallLog, claims: Sequence[Claim]) -> list[Verdict]:
    """One verdict for each sentence. Two different ones count as unclear."""
    if not claims:
        return []
    verdicts = await ask(
        sarvam,
        log,
        prompt=MEANING_CHECK_PROMPT,
        items="\n\n".join(map(_item, range(1, 99), claims)),
        letter="D",
        count=len(claims),
        words=("FAIR", "CHANGED", "UNCLEAR"),
        max_tokens=MAX_OUTPUT_TOKENS,
    )
    said: dict[str | None, Verdict] = {"FAIR": "fair", "CHANGED": "changed"}
    return [said.get(verdict, "unclear") for verdict in verdicts]


async def taken_back(
    sarvam: SarvamClient, log: CallLog, asked: Sequence[tuple[str, str]]
) -> list[bool]:
    """For each memory and later words: whether the words take it back. Only a clear yes counts."""
    if not asked:
        return []
    items = [
        f'<item ref="D{number}">\n<note>The reader: {_inert(memory)}</note>\n'
        f"<words>{_inert(words[:MAX_WORDS])}</words>\n</item>"
        for number, (memory, words) in enumerate(asked, start=1)
    ]
    verdicts = await ask(
        sarvam,
        log,
        prompt=TAKE_BACK_PROMPT,
        items="\n\n".join(items),
        letter="D",
        count=len(asked),
        words=("BACK", "KEEPS", "OTHER"),
        max_tokens=MAX_OUTPUT_TOKENS,
    )
    return [verdict == "BACK" for verdict in verdicts]


Relation = Literal["replaces", "refines", "repeats", "unrelated", "unclear"]


@dataclass(frozen=True, slots=True)
class Pair:
    """A memory, and later words that would close it."""

    note: str
    sources: Sequence[tuple[str, str]]  # The later words, and what they are about.
    own: bool = False  # The person wrote the note, as "I".


async def relations(sarvam: SarvamClient, log: CallLog, pairs: Sequence[Pair]) -> list[Relation]:
    """What later words do to an older note. Two different verdicts count as unclear.

    It knows nothing about books, so that another assistant can ask it too. Time is not its part:
    the code compares the dates before and after it.
    """
    if not pairs:
        return []
    verdicts = await ask(
        sarvam,
        log,
        prompt=RELATION_PROMPT,
        items="\n\n".join(map(_pair, range(1, 99), pairs)),
        letter="D",
        count=len(pairs),
        words=("REPLACES", "REFINES", "REPEATS", "UNRELATED", "UNCLEAR"),
        max_tokens=MAX_OUTPUT_TOKENS,
    )
    said: dict[str | None, Relation] = {
        "REPLACES": "replaces",
        "REFINES": "refines",
        "REPEATS": "repeats",
        "UNRELATED": "unrelated",
    }
    return [said.get(verdict, "unclear") for verdict in verdicts]


def _pair(number: int, pair: Pair) -> str:
    note = _inert(pair.note)
    # A note of a run has no subject: "Sees the lamp as a promise."
    note = f", in their own words: {note}" if pair.own else f" {note[:1].lower()}{note[1:]}"
    lines = [f'<item ref="D{number}">', f"<note>The person{note}</note>"]
    for words, about in pair.sources:
        lines.append(f"<words>{_inert(words[:MAX_WORDS])}</words>")
        if about:
            lines.append(f"<about>{_inert(about[:300])}</about>")
    return "\n".join([*lines, "</item>"])


def _item(number: int, claim: Claim) -> str:
    lines = [f'<item ref="D{number}">']
    for words, about in claim.sources:
        lines.append(f"<words>{_inert(words[:MAX_WORDS])}</words>")
        if about:
            lines.append(f"<about>{_inert(about[:300])}</about>")
    if claim.before:
        lines.append(f"<before>{_inert(claim.before)}</before>")
    # A memory has no subject. With "Hates the sea" the model does not see who hates it.
    said = _inert(claim.text)
    said = f"means: {said}" if claim.own else f"{said[:1].lower()}{said[1:]}"
    lines.append(f"<sentence>The reader {said}</sentence>")
    return "\n".join([*lines, "</item>"])


def _inert(text: str) -> str:
    """Stop the words of the reader and the book from closing or opening our own tags."""
    tags = r"<(?=/?(?:item|note|words|about|before|sentence)\b)"
    return re.sub(tags, "(", " ".join(text.split()), flags=re.IGNORECASE)
