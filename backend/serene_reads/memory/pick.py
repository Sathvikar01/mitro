"""Check the notes of the reader that the answer call chose.

Similar vectors cannot choose them: two sentences about Alice are always alike
(docs/phase-6-1-1-report.md). The answer call reads the passages, so it can judge each note without
an extra call. It still says YES to a few wrong notes. This small call reads only those, so most
questions do not need it.
"""

from __future__ import annotations

import re

from serene_reads.ai.prompts import NOTE_CHECK_PROMPT, load
from serene_reads.ai.sarvam import CallLog, SarvamClient
from serene_reads.ai.validation import CheckedAnswer, fitting
from serene_reads.memory.recall import Recalled

MAX_OUTPUT_TOKENS = 200
MAX_WORDS = 400  # Of one note.


async def check(
    sarvam: SarvamClient,
    log: CallLog,
    question: str,
    selected: str,
    answer: CheckedAnswer,
    notes: list[Recalled],
) -> list[Recalled] | None:
    """Those of the notes that pass, or None when the reply has no verdict at all."""
    lines = [selected, *(c.quote for c in answer.citations)]
    if answer.status != "from_memory":
        lines.append(answer.answer)
    messages = [
        {"role": "system", "content": load(NOTE_CHECK_PROMPT)},
        {
            "role": "user",
            "content": "\n\n".join(
                [
                    f"<question>\n{inert(question)}\n</question>",
                    f"<lines>\n{inert(chr(10).join(filter(None, lines)))}\n</lines>",
                    note_blocks(notes),
                ]
            ),
        },
    ]
    reply = await sarvam.chat(
        messages, log, prompt_version=NOTE_CHECK_PROMPT, max_tokens=MAX_OUTPUT_TOKENS
    )
    if not re.search(r"\b(?:YES|NO)\b", reply):
        return None
    return by_refs(fitting(reply), notes)


def by_refs(refs: list[str], notes: list[Recalled]) -> list[Recalled]:
    """The real notes behind the refs. A ref that no note has is ignored."""
    known = {f"M{i}": note for i, note in enumerate(notes, start=1)}
    return [known[ref] for ref in refs if ref in known]


def note_blocks(notes: list[Recalled]) -> str:
    """The reader's own words. The English text of a memory lost names and details."""
    parts = []
    for i, note in enumerate(notes, start=1):
        about = f'\n(about: "{inert(note.about[:MAX_WORDS])}")' if note.about else ""
        parts.append(f'<note ref="M{i}">\n{inert(note.words[:MAX_WORDS])}{about}\n</note>')
    return "\n\n".join(parts)


def inert(text: str) -> str:
    """Stop the words of a reader or a book from closing or opening our own tags."""
    tags = r"<(?=/?(?:passage|selected|question|memory|note|wish|lines)\b)"
    return re.sub(tags, "(", text, flags=re.IGNORECASE)
