"""An assistant for work, as a policy. No product uses it: it tests that the contract is general."""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import datetime
from uuid import UUID

from mitro.domains.contract import Change, DomainPolicy, Evidence, Scope

# An opinion has its own kind, so that "I would rather use X" does not look like a decision.
KINDS = frozenset(("project", "decision", "opinion", "preference", "commitment", "fact"))
# A question is no evidence here. A message of a colleague has another author, so it is not either.
EVIDENCE_KINDS = frozenset(("note", "message", "setting"))

# Well-known shapes only. A random word that is a password, without a label, is not found.
_SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY"
    r"|\b(?:sk|pk|rk)[-_][\w-]{16,}|\bAKIA[A-Z0-9]{16}\b|\bgh[oprsu]_\w{20,}|\bxox[a-z]-[\w-]{10,}"
    r"|\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]+"
    r"|\b\w+://[^\s:/@]+:[^\s/@]+@"
    r"|\bgithub_pat_\w{20,}"
    r"|(?i:(?<![^\W_])(?:password|passphrase|pass ?code|pwd|api[ _-]?key|token|pin"
    r"|secret(?:[ _-]access)?(?:[ _-]key)?)(?: is|\s*[:=])\s*\S+)"
)
# "Dana: send the draft". The contract has no field for the owner, so the sentence names them.
_OWNER = re.compile(r"[^\W\d_][^:\n]{0,59}: \S")


def policy(
    confidential: frozenset[UUID], until: Mapping[UUID, datetime], now: datetime
) -> DomainPolicy:
    """`confidential`: projects that show only inside themselves. `until`: when the fact in an
    event ends, if the user said so. An ended fact is hidden, and it is not rewritten."""

    def visible(evidence: Evidence, here: Scope) -> bool:
        project = evidence.scope.container
        if project in confidential and project != here.container:
            return False
        end = until.get(evidence.event_id)
        return end is None or now < end

    return DomainPolicy(
        kinds=KINDS,
        evidence_kinds=EVIDENCE_KINDS,
        visible=visible,
        screen=_screen,
        refuse=_refuse,
    )


def _screen(text: str) -> str | None:
    return "secret" if _SECRET.search(text) else None


def _refuse(change: Change, events: Mapping[UUID, Evidence]) -> str | None:
    if change.target and change.target.kind != change.kind:
        return "other_kind"  # The opinion of the user does not end a decision of the team.
    if any(_SECRET.search(events[span.event_id].words) for span in change.spans):
        return "secret"  # The rest of such a note stays out too: a later quote could show it.
    # The kind is a claim too: "Should we use X?" is no decision, although the words are exact.
    typed = all(events[span.event_id].kind == "setting" for span in change.spans)
    if change.text and change.fair != "yes" and not typed:
        return "not_fair"
    if change.kind == "commitment" and change.text and not _OWNER.match(change.text):
        return "no_owner"
    return None
