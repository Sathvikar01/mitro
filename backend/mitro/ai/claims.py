"""Check each sentence of a text about a book against the passages that the model was shown.

A real quote can stand next to an invented ending, and an ending needs no new name: "She dies in the
final chapter." So one small call reads each sentence beside the passages. A sentence without proof
does not reach the reader, the voice or the history.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from mitro.ai.prompts import CLAIM_CHECK_PROMPT
from mitro.ai.sarvam import CallLog, SarvamClient
from mitro.ai.validation import InvalidAnswer
from mitro.ai.verdicts import ask

MAX_OUTPUT_TOKENS = 1200
# It does not repeat the sentence: the correction must not teach an ending to the model.
UNPROVEN = (
    "The reply tells something that the passages do not show, or agrees with something in the"
    " question that they do not show. Tell only what the passages show. When they do not answer the"
    " question, say shortly what they do tell."
)
_END = re.compile(r"(?<![\s.]\w)(?<!\bMr)(?<!\bMrs)(?<!\bDr)(?<!\bSt)[.!?।]+[\"”’')]*\s+|\n+")


def sentences(text: str) -> list[str]:
    """The sentences with their own marks. Together they are the text."""
    ends = [m.end() for m in _END.finditer(text)]
    parts = [text[a:b] for a, b in zip([0, *ends], [*ends, len(text)], strict=True)]
    return [part for part in parts if part.strip()]


async def unproven(
    sarvam: SarvamClient,
    log: CallLog,
    question: str,
    parts: Sequence[str],
    passages: Sequence[str],
) -> set[int]:
    """The places of the sentences without proof. Two different verdicts are no proof."""
    if not parts:
        return set()
    lines = [f'<passage ref="P{i}">\n{_inert(p)}\n</passage>' for i, p in enumerate(passages, 1)]
    lines.append(f"<question>\n{_inert(question)}\n</question>")
    lines += [f'<sentence ref="S{i}">{_inert(s)}</sentence>' for i, s in enumerate(parts, 1)]
    verdicts = await ask(
        sarvam,
        log,
        prompt=CLAIM_CHECK_PROMPT,
        items="\n\n".join(lines),
        letter="S",
        count=len(parts),
        words=("TEXT", "WORD", "NONE", "VIEW", "NO"),
        max_tokens=MAX_OUTPUT_TOKENS,
    )
    return {i for i, verdict in enumerate(verdicts) if verdict in ("NO", None)}


async def refuse_unproven(
    sarvam: SarvamClient, log: CallLog, question: str, text: str, passages: Sequence[str]
) -> None:
    """For a text that is written again as a whole when one sentence has no proof."""
    if await unproven(sarvam, log, question, sentences(text), passages):
        raise InvalidAnswer(UNPROVEN, "unproven_claim")


def _inert(text: str) -> str:
    """Stop the book and the answer from closing or opening our own tags."""
    return re.sub(r"<(?=/?(?:passage|question|sentence)\b)", "(", text.strip(), flags=re.I)
