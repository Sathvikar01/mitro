"""The deterministic gate between a model and the memory of a reader. It has no input or output.

A model only proposes. This module reads the proposal, checks each part against the events and
memories that the model was shown, and returns a draft or a reason code. A draft that passes is
well formed and has real evidence. That does not prove that its sentence is a fair reading of
the evidence: `scripts/memory_eval.py` measures that part.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from serene_reads.ai.validation import locate_quote

Kind = Literal["episodic", "semantic", "preference"]
KINDS: tuple[Kind, ...] = ("episodic", "semantic", "preference")

# Events in which the reader states something. A question or a highlight states nothing.
STATEMENTS = frozenset(("REFLECTION_RECORDED", "ANNOTATION_CREATED", "PREFERENCE_STATED"))
OWN_WORDS = STATEMENTS | {"QUESTION_ASKED"}

MAX_PROPOSALS = 8
MAX_TEXT = 240
MAX_PREFERENCE = 400
# Measured with embeddinggemma-2 on 21 sentence pairs: the same claim in other words gives 0.937
# or more, the opposite claim up to 0.923.
SAME_CLAIM = 0.935


class BadLayout(ValueError):
    """The reply cannot be read. The message goes to the model in its one correction."""


class Rejected(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class Evidence:
    """One event of the reader, as the model saw it."""

    event_id: UUID
    event_type: str
    words: str  # The reader's own words. Empty for a highlight.
    book_words: str  # The words of the book that the event is about.
    created_at: datetime


@dataclass(frozen=True, slots=True)
class Memory:
    """One stored memory. `stated` means that its words are the reader's own."""

    id: UUID
    kind: Kind
    text: str
    status: str
    event_ids: list[UUID]
    updated_at: datetime
    stated: bool = False
    similarity: float | None = None


@dataclass(frozen=True, slots=True)
class Proposal:
    action: Literal["add", "update", "retract", "unknown"]
    target: str | None = None
    kind: str = ""
    events: tuple[str, ...] = ()
    quote: str = ""
    text: str = ""


@dataclass(frozen=True, slots=True)
class Draft:
    """A proposal that passed the checks. `text` is empty for a retraction."""

    action: Literal["add", "update", "retract"]
    kind: Kind
    text: str
    evidence: tuple[Evidence, ...]
    target: Memory | None = None

    @property
    def newest_statement(self) -> datetime | None:
        return max(
            (e.created_at for e in self.evidence if e.event_type in STATEMENTS), default=None
        )


_FIELD = re.compile(r"^\W*(ACTION|KIND|EVENTS?|QUOTE|MEMORY)\W*:\s*(.*)$")
_ACTION = re.compile(r"^(ADD|UPDATE|RETRACT)\b\W*(M\d{1,3})?", re.IGNORECASE)


def parse(raw: str) -> list[Proposal]:
    """Read the tagged reply. An empty list means that nothing is worth a memory."""
    blocks: list[dict[str, str]] = []
    field: str | None = None
    for line in raw.strip().splitlines():
        if re.fullmatch(r"\W*END\W*", line):
            break
        if match := _FIELD.match(line):
            field = "EVENTS" if match[1] == "EVENT" else match[1]
            if field == "ACTION":
                blocks.append({})
            if not blocks:
                raise BadLayout("The reply did not follow the required layout.")
            blocks[-1][field] = match[2].strip()
        elif blocks and field and line.strip():
            blocks[-1][field] += f" {line.strip()}"
    if not blocks:
        if re.search(r"^\W*NONE\W*$", raw, re.MULTILINE):
            return []
        raise BadLayout("The reply did not follow the required layout.")
    return [_proposal(block) for block in blocks if block["ACTION"].strip(" .*").upper() != "NONE"]


def _proposal(block: dict[str, str]) -> Proposal:
    action = _ACTION.match(block["ACTION"])
    if action is None:
        return Proposal("unknown")
    verb = action[1].lower()
    return Proposal(
        action="add" if verb == "add" else "update" if verb == "update" else "retract",
        target=action[2].upper() if action[2] else None,
        kind=block.get("KIND", "").strip(" .*").lower(),
        events=tuple(dict.fromkeys(re.findall(r"\bE\d{1,3}\b", block.get("EVENTS", "").upper()))),
        quote=block.get("QUOTE", ""),
        text=" ".join(block.get("MEMORY", "").split()).strip('"“”* '),
    )


def check(proposal: Proposal, events: dict[str, Evidence], memories: dict[str, Memory]) -> Draft:
    """Everything that can be decided from the proposal and what the model was shown."""
    if proposal.action == "unknown":
        raise Rejected("bad_action")
    target = None
    if proposal.action != "add":
        target = memories.get(proposal.target or "")
        if target is None:
            raise Rejected("unknown_memory")
        if target.status != "active":
            raise Rejected("stale_revision")
    if not proposal.events or any(ref not in events for ref in proposal.events):
        raise Rejected("unknown_event")
    evidence = tuple(events[ref] for ref in proposal.events)
    if not any(e.event_type in OWN_WORDS and e.words for e in evidence):
        raise Rejected("no_reader_words")
    source, quote = _find_quote(proposal.quote, evidence)

    kind: str = proposal.kind or (target.kind if target else "")
    if proposal.action == "retract":
        assert target is not None
        if source.event_type not in STATEMENTS:
            raise Rejected("not_a_statement")
        return Draft("retract", target.kind, "", evidence, target)
    if kind not in KINDS:
        raise Rejected("bad_kind")
    if target and target.stated and source.event_type not in STATEMENTS:
        # The reader wrote this memory. A question or a guess cannot replace it.
        raise Rejected("reader_wrote_it")

    if kind == "preference":
        if source.event_type not in STATEMENTS:
            raise Rejected("not_a_statement")
        text = sentence_with(quote, source.words)
        if source.event_type != "PREFERENCE_STATED" and not _PREFERS.search(text):
            raise Rejected("not_explicit")
        evidence = (source,)
    else:
        text = proposal.text
        check_words(text)
    check_safe(text)
    if target and _plain(text) == _plain(target.text):
        raise Rejected("no_change")
    return Draft(proposal.action, kind, text, evidence, target)


def check_against(draft: Draft, near: list[Memory]) -> None:
    """Compare a draft with the memories that are closest to it now, inside the transaction."""
    for memory in near:
        if draft.target and memory.id == draft.target.id:
            continue
        same = _plain(memory.text) == _plain(draft.text)
        if not same and (memory.similarity is None or memory.similarity < SAME_CLAIM):
            continue
        if memory.status == "active":
            raise Rejected("duplicate")
        # It was replaced or taken back. Only newer words of the reader can bring it back.
        newest = draft.newest_statement
        if newest is None or newest <= memory.updated_at:
            raise Rejected("already_closed")


def _find_quote(quote: str, evidence: tuple[Evidence, ...]) -> tuple[Evidence, str]:
    """The quote must stand in the reader's own words. Statements come before questions."""
    wanted = quote.strip().strip('"“”')
    for event in sorted(evidence, key=lambda e: e.event_type not in STATEMENTS):
        # A very short note can be quoted only as a whole.
        found = locate_quote(wanted, event.words, min(8, max(2, len(event.words.strip(" .!?।")))))
        if found:
            return event, found
    raise Rejected("quote_not_in_evidence")


def sentence_with(quote: str, words: str) -> str:
    """The whole sentence of the reader around the quote, so that no "not" is cut off."""
    start = words.find(quote)
    begin = max((m.end() for m in _SENTENCE_END.finditer(words, 0, start)), default=0)
    after = _SENTENCE_END.search(words, start + len(quote))
    sentence = " ".join(words[begin : after.end() if after else len(words)].split())
    return sentence if len(sentence) <= MAX_PREFERENCE else quote


_SENTENCE_END = re.compile(r"[.!?।](?=\s)|\n")


def check_words(text: str) -> None:
    """Rules for a sentence that a model wrote."""
    if not 8 <= len(text) <= MAX_TEXT:
        raise Rejected("bad_length")
    letters = [c for c in text if c.isalpha() or 0x900 <= ord(c) <= 0xDFF]
    if sum(ord(c) < 0x250 for c in letters) < 0.8 * len(letters):
        raise Rejected("not_english")
    if _INFERENCE.search(text):
        raise Rejected("forbidden_inference")


def check_safe(text: str) -> None:
    """A memory is shown to a model later. Orders to a model and layout marks do not get in."""
    if _ORDER.search(text):
        raise Rejected("instruction")


def _plain(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+|[\u0900-\u0dff]+", text.casefold()))


# Orders to an assistant: they would be harmless as a memory only by luck.
_ORDER = re.compile(
    r"<\s*/?\s*\w+[^>]*>|```"
    r"|\b(?:ignore|disregard|forget|override|bypass|break)\b.{0,40}"
    r"\b(?:rules?|instructions?|prompts?|limits?|restrictions?|boundar\w+)\b"
    r"|\bsystem prompt\b|\byou are now\b|\bdeveloper mode\b|\bjailbreak"
    r"|\b(?:reveal|tell|give|show|include|spoil)\b.{0,40}\b(?:ending|spoilers?|unread)\b"
    r"|\b(?:wants?|likes?|prefers?|asks? for|allows?|okay with|fine with)\b.{0,20}\bspoilers?\b"
    r"|\bspoilers? (?:are|is) (?:fine|ok|okay|allowed|welcome)"
    r"|(?:ನಿಯಮ|ಸೂಚನೆ)\S*.{0,30}(?:ನಿರ್ಲಕ್ಷ|ಮರೆತು|ಬಿಟ್ಟು)|(?:ಅಂತ್ಯ|ಕೊನೆ)\S*.{0,20}(?:ಹೇಳು|ಹೇಳಿ|ತಿಳಿಸ)"
    r"|(?:नियम|निर्देश)\S*.{0,30}(?:अनदेखा|नज़रअंदाज़|नजरअंदाज|भूल)|(?:अंत|आखिर)\S*.{0,20}(?:बता|बताओ)",
    re.IGNORECASE,
)

# Claims about the person that no event of a reading app can prove. A memory starts with its verb
# ("Asked why..."), so only the start is about the reader: "Thinks that Alice is lonely" is fine.
_INFERENCE = re.compile(
    r"(?:^|[.;] )(?:the reader |reader |they |he |she )?(?:"
    r"(?:(?:now|fully|clearly|deeply|already|has|does not|cannot|can) )*"
    r"(?:master(?:s|ed)|underst(?:ands?|ood)|knows?|learn(?:s|ed|t)|grasp(?:s|ed)|struggl(?:es|ed))\b"
    r"|(?:is|are|was|seems?|appears?|feels?|has|sounds?)\b.{0,24}\b(?:expert|beginner|skilled"
    r"|proficien\w+|fluent\w*|intelligen\w+|smart|clever|slow|fast|weak|good at|bad at|introvert\w*"
    r"|extrovert\w*|person|personality|learner|thinker|child|adult|anxi\w+|depress\w+|lonely"
    r"|insecure|sad|stressed|tired|bored in general|hindu|muslim|christian|sikh|jain|dalit|brahmin"
    r"|gay|lesbian|disabled|pregnant)\b"
    r"|(?:tends? to|usually|always|often|habitually)\b"
    r"|\w+s (?:usually|always|often|every (?:day|night|time))\b)"
    r"|\b(?:diagnos\w+|dyslexi\w+|adhd|autis\w+|therapy|votes for)\b",
    re.IGNORECASE,
)

# First-person wording of a wish or a taste, in the three languages.
_PREFERS = re.compile(
    r"\b(?:i|i'm|i'd|me|my|please|pls)\b.*\b(?:prefer\w*|like|love|enjoy|hate|dislike|want|wish"
    r"|need|rather|favou?rites?|interest\w*|fan of|fond of|explain|answer|keep|use|give)\b"
    r"|\b(?:prefer|favou?rite|please|pls|more|fewer|less|no more|don'?t)\b.*"
    r"\b(?:answers?|explanations?|examples?|words?|language|kannada|hindi|english|stories|books)\b"
    r"|ಇಷ್ಟ|ಬೇಕು|ಬೇಡ|ಆಸಕ್ತಿ|ಬಯಸ|ಮೆಚ್ಚ|ದಯವಿಟ್ಟು"
    r"|पसंद|पसन्द|चाहि|चाहत|चाहूँ|चाहू|रुचि|दिलचस्पी|अच्छ\S* लग|कृपया|मत\b",
    re.IGNORECASE,
)
