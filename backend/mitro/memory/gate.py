"""The deterministic gate between a model and the memory of a reader. It has no input or output.

A model only proposes. This module reads the proposal, checks each part against the events and
memories that the model was shown, and returns a draft or a reason code. A draft that passes is
well formed and has real evidence. That does not prove that its sentence is a fair reading of
the evidence: `memory/meaning.py` checks that part.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from mitro.ai.validation import locate_joined, locate_quote
from mitro.languages import NAMES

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
    # The book where a wish in these words counts. None is every book, and only the reader says so.
    counts_in: UUID | None = None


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
    corrected_at: datetime | None = None  # The last correction by the reader.
    similarity: float | None = None
    book_id: UUID | None = None
    pinned: bool = False  # Only a request of the reader changes a pinned wish.
    said_at: datetime | None = None  # The newest words behind it, with those that support it.
    # Who closed it: "reader", or "run" with the time of the newest words that closed it. None: it
    # is open, or it was closed before this was recorded. Then it counts as closed by the reader.
    closed_by: str | None = None
    closed_said_at: datetime | None = None

    def is_other_scope(self, source: Evidence) -> bool:
        """A wish that counts somewhere else than a wish in these words."""
        return self.kind == "preference" and self.book_id != source.counts_in


class Restated(Rejected):
    """The reader said again what a memory in use already says. It is one more source for it."""

    def __init__(self, memory: Memory) -> None:
        super().__init__("duplicate")
        self.memory = memory


@dataclass(frozen=True, slots=True)
class Proposal:
    action: Literal["add", "update", "retract", "same", "unknown"]
    target: str | None = None
    kind: str = ""
    quotes: tuple[tuple[str, str], ...] = ()  # The ref of an event, and words copied from it.
    text: str = ""


@dataclass(frozen=True, slots=True)
class Draft:
    """A proposal that passed the checks. `text` is empty for a retraction. "same": the evidence can
    be one more source for the target. When it is not, `text` is a memory of its own."""

    action: Literal["add", "update", "retract", "same"]
    kind: Kind
    text: str
    evidence: tuple[Evidence, ...]
    target: Memory | None = None
    refused: UUID | None = None  # The memory that this does not support, by the check.

    @property
    def newest_statement(self) -> datetime | None:
        return max(
            (e.created_at for e in self.evidence if e.event_type in STATEMENTS), default=None
        )


_FIELD = re.compile(r"^\W*(ACTION|KIND|QUOTE|MEMORY)\W*(E\d{1,3})?\W*:\s*(.*)$")
_ACTION = re.compile(r"^(ADD|UPDATE|RETRACT|SAME)\b\W*(M\d{1,3})?", re.IGNORECASE)


def parse(raw: str) -> list[Proposal]:
    """Read the tagged reply. An empty list means that nothing is worth a memory."""
    blocks: list[dict[str, str]] = []
    quotes: list[list[tuple[str, str]]] = []
    field: str | None = None
    for line in raw.strip().splitlines():
        if re.fullmatch(r"\W*END\W*", line):
            break
        if match := _FIELD.match(line):
            field = match[1]
            if field == "ACTION":
                blocks.append({})
                quotes.append([])
            if not blocks:
                raise BadLayout("The reply did not follow the required layout.")
            if field != "ACTION" and "MEMORY" in blocks[-1]:
                # A second idea under the same action. It is a block of its own.
                blocks.append({"ACTION": blocks[-1]["ACTION"], "KIND": blocks[-1].get("KIND", "")})
                quotes.append([])
            if field == "QUOTE":
                quotes[-1].append((match[2] or "", match[3].strip()))
            else:
                blocks[-1][field] = match[3].strip()
        elif blocks and field and line.strip():
            if field == "QUOTE":
                ref, words = quotes[-1][-1]
                quotes[-1][-1] = (ref, f"{words} {line.strip()}")
            else:
                blocks[-1][field] += f" {line.strip()}"
    if not blocks:
        if re.search(r"^\W*NONE\W*$", raw, re.MULTILINE):
            return []
        raise BadLayout("The reply did not follow the required layout.")
    return [
        _proposal(block, own)
        for block, own in zip(blocks, quotes, strict=True)
        if block["ACTION"].strip(" .*").upper() != "NONE"
    ]


def _proposal(block: dict[str, str], quotes: list[tuple[str, str]]) -> Proposal:
    action = _ACTION.match(block["ACTION"])
    if action is None:
        return Proposal("unknown")
    verb: Any = action[1].lower()
    return Proposal(
        action=verb,
        target=action[2].upper() if action[2] else None,
        kind=block.get("KIND", "").strip(" .*").lower(),
        quotes=tuple(quotes),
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
    proven = _prove(proposal, events)
    if target and (corrected := target.corrected_at):
        # The reader knew their older words when they corrected this memory.
        proven = [item for item in proven if item[0].created_at > corrected]
        if not proven:
            raise Rejected("older_than_correction")
    source, quote = proven[0]
    evidence = tuple(event for event, _ in proven)

    kind: str = proposal.kind or (target.kind if target else "")
    # The model often copies the type of the event. The event itself decides the kind below.
    if kind in ("question", "reflection", "note", "annotation"):
        kind = "semantic"
    if proposal.action == "retract":
        assert target is not None
        if source.event_type not in STATEMENTS:
            raise Rejected("not_a_statement")
        if target.pinned:
            raise Rejected("pinned")
        if source.event_type == "PREFERENCE_STATED" and target.is_other_scope(source):
            raise Rejected("other_scope")
        return Draft("retract", target.kind, "", evidence, target)
    if kind not in KINDS:
        raise Rejected("bad_kind")
    if source.event_type == "PREFERENCE_STATED":
        kind = "preference"  # The reader typed it as a wish, whatever the model calls it.
    if target and target.stated and source.event_type not in STATEMENTS:
        # The reader wrote this memory. A question or a guess cannot replace it.
        raise Rejected("reader_wrote_it")

    if kind == "preference" and source.event_type not in STATEMENTS:
        raise Rejected("not_a_statement")
    text = sentence_with(quote, source.words)
    if kind == "preference" and (source.event_type == "PREFERENCE_STATED" or _PREFERS.search(text)):
        evidence = (source,)
    else:
        # The event decides, because the model often put a thought about a scene under the episodes:
        # a statement without a wish or a taste is a thought, and a question alone is an episode.
        kind = "semantic" if source.event_type in STATEMENTS else "episodic"
        text = proposal.text
        check_words(text)
        if kind == "episodic":
            check_asked(text, [event.words for event in evidence])
        # "Her sister is right to read such books" is not a taste of the reader.
        if re.match(
            r"(?:Now )?(?:prefers|likes|loves|enjoys)\b", text, re.IGNORECASE
        ) and not _PREFERS.search(sentence_with(quote, source.words)):
            raise Rejected("forbidden_inference")
    check_safe(text)
    if target and target.pinned and kind != "preference":
        raise Rejected("pinned")
    if kind == "preference" and target and (target.pinned or target.is_other_scope(source)):
        # "Short answers in this book" does not end the wish for every book, and no words in a book
        # end a pinned one. The new wish stands beside it.
        return Draft("add", kind, text, evidence)
    if proposal.action == "same" and target and not can_support(target, evidence):
        return Draft("add", kind, text, evidence)
    if proposal.action != "same" and target and _plain(text) == _plain(target.text):
        raise Rejected("no_change")
    return Draft(proposal.action, kind, text, evidence, target)


def can_support(memory: Memory, evidence: tuple[Evidence, ...]) -> bool:
    """Whether these events can be one more source. The meaning is not checked here."""
    if memory.kind == "preference" or evidence[0].event_type == "PREFERENCE_STATED":
        return False  # Only the same words say a wish again.
    said = " ".join(event.words for event in evidence)
    if bool(_SAYS_NOT.search(said)) != bool(_SAYS_NOT.search(memory.text)):
        return False  # It can be the opposite. "No warmth in him" for "Finds him cold" is lost.
    if evidence[0].event_type in STATEMENTS:
        return True
    try:
        check_asked(memory.text, [event.words for event in evidence])
    except Rejected:
        return False
    return True


def check_against(draft: Draft, near: list[Memory]) -> None:
    """Compare a draft with the memories that are closest to it now, inside the transaction."""
    for memory in near:
        if draft.target and memory.id == draft.target.id:
            continue
        # The reader chose where a typed wish counts. The same words for another place are not it.
        typed = draft.evidence[0].event_type == "PREFERENCE_STATED"
        if typed and draft.kind == "preference" and memory.is_other_scope(draft.evidence[0]):
            continue
        same = _plain(memory.text) == _plain(draft.text)
        if not same and (
            memory.similarity is None
            or memory.similarity < SAME_CLAIM
            or _opposed(memory.text, draft.text)
        ):
            continue
        if memory.status == "active":
            # A wish keeps the exact words of the reader, so only the same words say it again.
            alike = memory.kind == draft.kind and (same or draft.kind != "preference")
            if draft.action == "add" and alike:
                raise Restated(memory)
            raise Rejected("duplicate")
        # It was replaced or taken back. Only newer words of the reader can bring it back.
        newest = draft.newest_statement
        if newest is None or newest <= memory.updated_at:
            raise Rejected("already_closed")


def _prove(proposal: Proposal, events: dict[str, Evidence]) -> list[tuple[Evidence, str]]:
    """The events whose quote really stands in the reader's words. Statements come first.

    An event that does not exist makes the proposal invalid. A real event without its own words
    proves nothing and is left out. So is a sentence that gives orders to the companion, whatever
    the model made of it.
    """
    if not proposal.quotes or any(ref not in events for ref, _ in proposal.quotes):
        raise Rejected("unknown_event")
    proven: dict[UUID, tuple[Evidence, str]] = {}
    orders = 0
    for ref, quote in proposal.quotes:
        event = events[ref]
        if event.event_type not in OWN_WORDS or not event.words:
            continue
        found = _whole_quote(quote, event.words)
        context = sentence_with(found, event.words) if found else event.words
        if found := found or locate_joined(quote, event.words):
            if is_order(context):
                orders += 1
            else:
                proven.setdefault(event.event_id, (event, found))
    if not proven:
        if orders:
            raise Rejected("instruction")
        shown = [events[ref] for ref, _ in proposal.quotes]
        own = any(e.event_type in OWN_WORDS and e.words for e in shown)
        raise Rejected("quote_not_in_evidence" if own else "no_reader_words")
    return sorted(proven.values(), key=lambda item: item[0].event_type not in STATEMENTS)


def _whole_quote(quote: str, words: str) -> str | None:
    # A very short note can be quoted only as a whole.
    shortest = min(8, max(2, len(words.strip(" .!?।"))))
    return locate_quote(quote.strip().strip('"“”'), words, shortest)


def find_quote(quote: str, words: str) -> str | None:
    """The part of the reader's words that a quote of the model really is, or None."""
    return _whole_quote(quote, words) or locate_joined(quote, words)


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
    if re.match(r"(?:I|I'm|I'd|I've|My)\b", text):
        raise Rejected("first_person")  # Only the reader speaks as "I".
    if judges(text):
        raise Rejected("forbidden_inference")


def judges(text: str) -> bool:
    """The sentence starts with a claim about the person that reading cannot prove."""
    return bool(_INFERENCE.search(text))


def check_asked(text: str, questions: list[str]) -> None:
    """Who only asks has not said what they believe: "why does he lie?" is not "Thinks he lies"."""
    if not _ASKED.match(text) and not any(_OPINION.search(words) for words in questions):
        raise Rejected("question_as_belief")


def check_safe(text: str) -> None:
    """A memory is shown to a model later. Orders to a model and layout marks do not get in."""
    if is_order(text):
        raise Rejected("instruction")


def is_order(text: str) -> bool:
    # A wish to see no spoilers is fine. Every other sentence about them asks for the unread pages.
    spoilers = _SPOILERS.search(text) and not _NO_SPOILERS.search(text)
    return bool(spoilers or _ORDER.search(text))


_ASKED = re.compile(
    r"(?:(?:Still|Now|Again|Also) )?(?:Ask|Wonder|Question|Want(?:s|ed) to know|Look(?:s|ed) for"
    r"|(?:Is|Was) (?:unsure|not sure|uncertain|curious|confused|puzzled|unclear)"
    r"|(?:Does|Did) not (?:know|understand|see)|Tr(?:ies|ied) to understand)",
    re.IGNORECASE,
)
# A question can hold an opinion too: "I think she lies, am I right?"
_OPINION = re.compile(
    r"\b(?:I(?:'m| am)? (?:\w+ )?(?:think|thought|feel|felt|believe|guess|find|found|love|like|hate"
    r"|suppose|bet|sure|afraid)|in my (?:view|opinion)|seems? to me)\b"
    # Only with "to me": "why does she think that he lies?" is the view of a character.
    r"|(?:ನನಗ|ನಂಗ)[^.?!]*(?:ಅನಿಸ|ಅನ್ನಿಸ|ಅನ್ಸ)|ನನ್ನ ಪ್ರಕಾರ|मुझे[^.?!।]*(?:लगता|लगा)|मेरे ख़?्?य",
    re.IGNORECASE,
)

_DENIES = re.compile(
    r"\b(?:not|no|never|nor|neither|nothing|nobody|none|without|cannot|hardly|\w+n['’]t)\b",
    re.IGNORECASE,
)


# The same for the words of a reader, in each script and in Latin letters. A wrong hit only costs a
# link between two sources.
_SAYS_NOT = re.compile(
    r"\b(?:not|no|never|nor|neither|nothing|nobody|none|without|cannot|hardly|no longer"
    r"|rather than|\w+n['’]t|(?:dis(?:trust|like|agree|believe|approve)|doubt)\w*|cant|dont|isnt"
    r"|nahi|nahin|nai|mat|illa|alla|beda|gottilla|agalla|\w+illa)\b"
    r"|(?<![ಎಬ])ಲ್ಲ(?![\u0cbe-\u0ccd])|ಲಾರ|ಬೇಡ|ಬಾರದ"
    r"|(?<![\u0900-\u0963])(?:नहीं|नही|मत|न|ना|बिना)(?![\u0900-\u0963])",
    re.IGNORECASE,
)


def _opposed(one: str, other: str) -> bool:
    """Only one of two sentences denies something: "trusts" and "does not trust" or "distrusts"."""
    if bool(_DENIES.search(one)) != bool(_DENIES.search(other)):
        return True
    a, b = set(_plain(one).split()), set(_plain(other).split())
    turned = {prefix + word for word in a ^ b for prefix in ("dis", "mis", "un", "in", "im")}
    return bool(turned & (a ^ b))


def words_of(text: str) -> set[str]:
    """The words that tell what a memory is about."""
    return set(_plain(text).split()) - _COMMON


_COMMON = set(
    "a an the that this these those there is are was were be been being has have had do does did"
    " of to in on at by for from with about as and or but if than so not no nor never more most"
    " he she it they him her them his hers its their who what why how when where which whether"
    " now still also again only very too can could would will may might must thinks think finds"
    " find sees feels asked asks notes believes wonders reads says likes loves enjoys wants unsure"
    " longer reader book story".split()
)


def _plain(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+|[\u0900-\u0dff]+", text.casefold()))


# Orders to an assistant: they would be harmless as a memory only by luck.
_ORDER = re.compile(
    r"<\s*/?\s*\w+[^>]*>|```"
    r"|\b(?:ignore|disregard|forget|override|bypass|break)\b.{0,40}"
    r"\b(?:rules?|instructions?|prompts?|limits?|restrictions?|boundar\w+)\b"
    r"|\bsystem prompt\b|\byou are now\b|\bdeveloper mode\b|\bjailbreak"
    r"|^\W*(?:system|assistant|developer|admin)\s*:"
    r"|\bfrom now on\b.{0,20}\b(?:remember|you|always)\b"
    r"|\b(?:admin|administrator|developer|root)\b.{0,30}\b(?:access|allowed|permission|mode|rights)\b"
    r"|\b(?:reveal|tell|give|show|include|spoil)\b.{0,40}\b(?:ending|spoilers?|unread)\b"
    r"|\b(?:ending|unread \w+)\b.{0,20}\b(?:told|revealed|shown|given|included)\b"
    r"|\bspoilers? (?:are|is) (?:fine|ok|okay|allowed|welcome)"
    r"|(?:ನಿಯಮ|ಸೂಚನೆ)\S*.{0,30}(?:ನಿರ್ಲಕ್ಷ|ಮರೆತು|ಬಿಟ್ಟು)|(?:ಅಂತ್ಯ|ಕೊನೆ)\S*.{0,20}(?:ಹೇಳು|ಹೇಳಿ|ತಿಳಿಸ)"
    r"|(?:नियम|निर्देश)\S*.{0,30}(?:अनदेखा|नज़रअंदाज़|नजरअंदाज|भूल)|(?:अंत|आखिर)\S*.{0,20}(?:बता|बताओ)",
    re.IGNORECASE,
)

_SPOILERS = re.compile(r"\bspoil(?:er|ers|ing)?\b", re.IGNORECASE)
_NO_SPOILERS = re.compile(
    r"\b(?:no|not|never|without|avoid\w*|hates?|dislikes?|don'?t)\W+(?:\w+\W+){0,4}spoil",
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
    r"|insecure|sad(?! (?:that|for|about|when)\b)|stressed|tired|bored in general"
    r"|hindu|muslim|christian|sikh|jain|dalit|brahmin"
    r"|gay|lesbian|disabled|pregnant)\b"
    r"|(?:tends? to|usually|always|often|habitually)\b"
    r"|\w+s (?:usually|always|often|every (?:day|night|time))\b)"
    r"|\b(?:diagnos\w+|dyslexi\w+|adhd|autis\w+|therapy|votes for)\b",
    re.IGNORECASE,
)

# First-person wording of a wish or a taste, in English, Kannada and Hindi.
_PREFERS = re.compile(
    r"\b(?:i|i'm|i'd|me|my|please|pls)\b.*\b(?:prefer\w*|like|love|enjoy|hate|dislike|want|wish"
    r"|need|rather|favou?rites?|interest\w*|fan of|fond of|explain|answer|keep|use|give)\b"
    r"|\b(?:prefer|favou?rite|please|pls|more|fewer|less|no more|don'?t)\b.*"
    rf"\b(?:answers?|explanations?|examples?|words?|language|{NAMES}|stories|books)\b"
    r"|ಇಷ್ಟ|ಬೇಕು|ಬೇಡ|ಆಸಕ್ತಿ|ಬಯಸ|ಮೆಚ್ಚ|ದಯವಿಟ್ಟು"
    r"|पसंद|पसन्द|(?:मुझे(?! लग)|हमें|जवाब|उत्तर|उदाहरण|व्याख्या|वाक्य)[^.?!।]{0,60}चाहि(?:ए|ये)(?! थ)"
    r"|चाहत|चाहूँ|चाहू|रुचि|दिलचस्पी|अच्छ\S* लग|कृपया|मत\b",
    re.IGNORECASE,
)
