"""The reading companion as a policy. The rules stay in production and are imported from there.

`gate.is_order` and `gate.check_words` mix rules for every assistant with rules about books. They
have to be split before the engine can use them without this module (docs/memory-phase-2a).
"""

from __future__ import annotations

from collections.abc import Mapping
from uuid import UUID

from mitro.ai.prompts import DREAM_PROMPT, MEANING_CHECK_PROMPT, TAKE_BACK_PROMPT
from mitro.domains.contract import Change, DomainPolicy, Evidence, Scope
from mitro.memory import gate

PROMPTS = {"form": DREAM_PROMPT, "fair": MEANING_CHECK_PROMPT, "closes": TAKE_BACK_PROMPT}


def policy(reach: Mapping[UUID, int], furthest: Mapping[UUID, int | None]) -> DomainPolicy:
    """`reach`: how far into its book each event can look, from `recall.REACH`. `furthest`: the
    place of the reader in each book, or None for a finished book."""

    def visible(evidence: Evidence, here: Scope) -> bool:
        book = evidence.scope.container
        if book is None:
            return True  # A wish for every book tells nothing about a story.
        if book not in furthest:
            return False
        limit = furthest[book]
        # An event without a known place can tell the end, so it stays hidden.
        return limit is None or (evidence.event_id in reach and reach[evidence.event_id] <= limit)

    return DomainPolicy(
        kinds=frozenset(gate.KINDS),
        evidence_kinds=gate.OWN_WORDS,
        prompts=PROMPTS,
        visible=visible,
        screen=_screen,
        refuse=_refuse,
    )


def _screen(text: str) -> str | None:
    return "instruction" if gate.is_order(text) else None


def _refuse(change: Change, events: Mapping[UUID, Evidence]) -> str | None:
    sources = [events[span.event_id] for span in change.spans]
    for span, source in zip(change.spans, sources, strict=True):
        if gate.is_order(gate.sentence_with(span.quote, source.words)):
            return "instruction"  # The quote alone can hide that the sentence is an order.
    stated = any(source.kind in gate.STATEMENTS for source in sources)
    if not stated and (not change.text or change.kind == "preference"):
        return "not_a_statement"
    if not stated and change.target and change.target.own_words:
        return "reader_wrote_it"
    if not change.text or change.kind == "preference":
        return None  # A wish keeps the exact words, in any language.
    try:
        gate.check_words(change.text)
        if not stated:
            gate.check_asked(change.text, [source.words for source in sources])
    except gate.Rejected as problem:
        return problem.reason
    return None
