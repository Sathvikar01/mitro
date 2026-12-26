"""Choose the notes of the reader that belong to a question. Small model calls read only them.

Similar vectors cannot decide this: two sentences about Alice are always alike. No limit on the
similarity reached half of the useful notes without wrong ones (docs/phase-6-1-report.md). So the
vectors only bring the candidates, and the model says which of them belong.
"""

from __future__ import annotations

import asyncio
import re

from serene_reads.ai.prompts import FITS_PROMPT, PICK_PROMPT, load
from serene_reads.ai.sarvam import CallLog, SarvamClient, SarvamError
from serene_reads.memory.recall import Recalled

MAX_OUTPUT_TOKENS = 60
MAX_WORDS = 400  # Of one note, and of the selected words.


async def pick(
    sarvam: SarvamClient,
    log: CallLog,
    question: str,
    selected: str,
    candidates: list[Recalled],
    most: int,
) -> list[Recalled] | None:
    """At most `most` of the candidates, or None when the model gives no usable reply.

    Among six notes, the model likes to choose one. Alone with a note, it says NO to a wrong one. So
    each chosen note must also pass this second question.
    """
    if not candidates:
        return []

    async def ask(prompt: str, notes: list[Recalled]) -> str:
        messages = [
            {"role": "system", "content": load(prompt)},
            {"role": "user", "content": user_message(question, selected, notes)},
        ]
        return await sarvam.chat(messages, log, prompt_version=prompt, max_tokens=MAX_OUTPUT_TOKENS)

    try:
        reply = await ask(PICK_PROMPT, candidates)
        notes = chosen(reply, candidates)[:most]
        if not notes and not re.search(r"\bNONE\b", reply, re.I):
            return None
        verdicts = await asyncio.gather(*(ask(FITS_PROMPT, [note]) for note in notes))
    except SarvamError:
        return None
    if not all(v.strip() for v in verdicts):
        return None
    return [n for n, v in zip(notes, verdicts, strict=True) if re.match(r"\W*YES\b", v, re.I)]


def chosen(raw: str, candidates: list[Recalled]) -> list[Recalled]:
    """The real notes that the reply names. Every other word of it is ignored."""
    by_ref = {f"M{i}": note for i, note in enumerate(candidates, start=1)}
    refs = dict.fromkeys(re.findall(r"\bM\d{1,2}\b", raw))
    return [by_ref[ref] for ref in refs if ref in by_ref]


def user_message(question: str, selected: str, candidates: list[Recalled]) -> str:
    parts = []
    for i, note in enumerate(candidates, start=1):
        lines = [note.text, f"Their words: {note.words[:MAX_WORDS]}"]
        if note.about:
            lines.append(f'(about the words: "{note.about[:MAX_WORDS]}")')
        parts.append(f'<note ref="M{i}">\n{_inert(chr(10).join(lines))}\n</note>')
    if selected:
        parts.append(f"<selected>\n{_inert(selected[:MAX_WORDS])}\n</selected>")
    parts.append(f"<question>\n{_inert(question)}\n</question>")
    return "\n\n".join(parts)


def _inert(text: str) -> str:
    """Stop the words of a reader or a book from closing or opening our own tags."""
    return re.sub(r"<(?=/?(?:note|selected|question)\b)", "(", text, flags=re.IGNORECASE)
