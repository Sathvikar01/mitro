"""What the memory engine asks of an application, and the checks that hold in every application.

The checks here need no model and no network, so they hold when a model is wrong or silent. A
domain can add a refusal. It is asked only after these checks, so it cannot switch one off.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal
from uuid import UUID

Author = Literal["user", "other", "assistant", "system"]
# The engine maps the answer of a model to these. "unknown" is also a failed or missing answer.
Verdict = Literal["yes", "no", "unknown"]


@dataclass(frozen=True, slots=True)
class Scope:
    """Whose memory it is, and where it counts. No container means everywhere."""

    subject: UUID
    container: UUID | None = None


@dataclass(frozen=True, slots=True)
class Evidence:
    """One recorded event."""

    event_id: UUID
    scope: Scope  # Where the words count. Only the user makes that wider.
    said_at: datetime  # Time order uses this one, because an event can arrive late.
    recorded_at: datetime
    author: Author
    kind: str
    # Private, so no repr shows them. They are proof only when the author is the user.
    words: str = field(repr=False)
    context: str = field(default="", repr=False)  # Words of others about it. Never proof.
    private: bool = False  # The user asked for no memory of it.


@dataclass(frozen=True, slots=True)
class Span:
    """The part of `Evidence.words` that proves a claim: `words[start:end] == quote`.

    The offsets count Unicode code points from 0, as Python does. JavaScript counts UTF-16 units,
    so a character above U+FFFF is 2 there. PostgreSQL counts code points from 1.
    """

    event_id: UUID
    start: int
    end: int
    quote: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class Memory:
    """What the checks need to know about a stored memory."""

    scope: Scope
    kind: str
    said_at: datetime  # The newest words behind it, with those that only support it.
    own_words: bool = False  # The user wrote the sentence, not a model.
    corrected_at: datetime | None = None  # The last correction by the user.
    # Closed by the engine: when the words that closed it were said. By the user: that moment.
    closed_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Change:
    """One proposal of the engine. Actions of the user, such as a correction, do not come here."""

    scope: Scope
    kind: str
    text: str = field(repr=False)  # Empty: only end the target.
    spans: tuple[Span, ...]
    fair: Verdict = "unknown"  # Does `text` say what the user said?
    # The memory that this closes. A new claim beside a corrected memory has no target, and nothing
    # here can see that: the caller must look for the memory it contradicts.
    target: Memory | None = None
    closes: Verdict = "unknown"  # Do the words really close the target?
    revives: Memory | None = None  # A closed memory that says the same as `text`.


@dataclass(frozen=True, slots=True)
class DomainPolicy:
    """The rules of one application. A refusal is a short code, and None means no objection."""

    kinds: frozenset[str]
    evidence_kinds: frozenset[str]
    visible: Callable[[Evidence, Scope], bool]  # May this evidence show at this place now?
    screen: Callable[[str], str | None]  # For each text that would be stored.
    refuse: Callable[[Change, Mapping[UUID, Evidence]], str | None]


def check(change: Change, events: Mapping[UUID, Evidence], policy: DomainPolicy) -> str | None:
    """The code of the first refusal, or None. `events` holds what still exists in the ledger."""
    if reason := _refusal(change, events):
        return reason
    if change.kind not in policy.kinds:
        return "bad_kind"
    if any(events[span.event_id].kind not in policy.evidence_kinds for span in change.spans):
        return "bad_event_kind"
    for text in (change.text, *(span.quote for span in change.spans)):
        if reason := policy.screen(text):
            return reason
    return policy.refuse(change, events)


def can_show(evidence: Iterable[Evidence], here: Scope, policy: DomainPolicy) -> bool:
    """A memory is as hidden as the most hidden evidence behind it, and hidden without any."""
    sources = list(evidence)
    return bool(sources) and all(
        e.scope.subject == here.subject and not e.private and policy.visible(e, here)
        for e in sources
    )


def check_span(span: Span, evidence: Evidence) -> str | None:
    """Whether the user really wrote this quote, at this place."""
    if evidence.author != "user":
        return "not_the_user"
    inside = 0 <= span.start < span.end <= len(evidence.words)
    if not inside or evidence.words[span.start : span.end] != span.quote or not span.quote.strip():
        return "quote_not_in_evidence"
    return None


def _refusal(change: Change, events: Mapping[UUID, Evidence]) -> str | None:
    if not change.spans:
        return "no_proof"
    if not change.text.strip() and change.target is None:
        return "empty_change"
    for span in change.spans:
        evidence = events.get(span.event_id)
        if evidence is None:
            return "unknown_event"
        if reason := _evidence_refusal(evidence, change.scope) or check_span(span, evidence):
            return reason
    return _time_refusal(change, events) or _verdict_refusal(change, events)


def _evidence_refusal(evidence: Evidence, scope: Scope) -> str | None:
    if evidence.scope.subject != scope.subject:
        return "other_subject"
    if evidence.private:
        return "private"
    if evidence.scope.container not in (None, scope.container):
        return "other_container"  # Words from one container would show in another one.
    if evidence.said_at > evidence.recorded_at:
        return "bad_time"  # A time in the future would win against every later correction.
    return None


def _time_refusal(change: Change, events: Mapping[UUID, Evidence]) -> str | None:
    # Every span counts, not only the newest one. Otherwise an old statement could pass with the
    # time of a new remark. The caller leaves out older spans before it asks a model.
    oldest = min(events[span.event_id].said_at for span in change.spans)
    if target := change.target:
        if target.scope.subject != change.scope.subject:
            return "other_subject"
        if target.scope != change.scope:
            return "other_container"
        if target.closed_at:
            return "stale_revision"
        if target.corrected_at and oldest <= target.corrected_at:
            return "older_than_correction"
        if oldest <= target.said_at:
            return "older_statement"
    if closed := change.revives:
        if closed.scope.subject != change.scope.subject:
            return "other_subject"
        if closed.closed_at is None or oldest <= closed.closed_at:
            return "already_closed"
    return None


def _verdict_refusal(change: Change, events: Mapping[UUID, Evidence]) -> str | None:
    if change.target and change.closes != "yes":
        return "not_closing"
    if change.text.strip() and change.fair == "no":
        return "not_fair"
    # Without an opinion, only the whole words of the user pass, such as a typed setting. A part
    # does not: a "not" can be cut off. A domain can ask for a "yes" here too.
    whole = {_flat(events[span.event_id].words) for span in change.spans}
    if change.text.strip() and change.fair != "yes" and _flat(change.text) not in whole:
        return "not_fair"
    return None


def _flat(text: str) -> str:
    return " ".join(text.split())
