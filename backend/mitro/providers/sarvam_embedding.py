"""Embeddings of Sarvam (https://docs.sarvam.ai/api/token-factory/models/embeddinggemma-2)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

import httpx

from mitro.providers.base import Calls, Cost, HttpProvider, Limits
from mitro.providers.embedding import Calibration, Recipe, Role, Space, Vector, finish, prepare
from mitro.providers.sarvam import NAME, classify

# The service adds no words of its own, so the task stands in the text.
RECIPE = Recipe(
    query_prefix="task: search result | query: ", document_prefix="title: {title} | text: "
)


def sarvam_space(model: str, version: str, dimensions: int) -> Space:
    return Space(NAME, model, version, dimensions, normalised=True, recipe=RECIPE)


@dataclass(frozen=True, slots=True)
class SarvamEmbedder:
    http: httpx.AsyncClient
    space: Space
    price: Cost | None = None  # For a million input tokens.
    # The documentation has no limit. This one is ours, and above what production sends now.
    max_texts: int = 100
    limits: Limits = field(default_factory=Limits)

    def __post_init__(self) -> None:
        space = self.space
        if space != sarvam_space(space.model, space.version, space.dimensions):
            raise ValueError("this adapter does not make the vectors of this space")

    async def embed(
        self,
        texts: Sequence[str],
        role: Role,
        calls: Calls,
        *,
        titles: Sequence[str | None] | None = None,
    ) -> list[Vector]:
        final = prepare(self.space, texts, role, titles, self.max_texts)
        if not final:
            return []
        # The service refuses a size in the request. A model with another size fails at the check.
        body = {"model": self.space.model, "input": final}
        http = HttpProvider(NAME, self.http, self.limits, classify)
        data, attempt = await http.post(
            "embedding", self.space.model, "/v2/embeddings", body, calls
        )
        return finish(self.space, data, attempt, len(final), self.price)


# Not a default. These are the numbers in the code of 2026-12-29, with what is known about them.
MEASURED_SPACE = sarvam_space("embeddinggemma-2", "v1", 768)
MEASURED = (
    Calibration(
        space_id=MEASURED_SPACE.id,
        purpose="same_claim",
        value=0.935,
        day=date(2026, 12, 25),
        origin="measured",
        data_id="memory/gate.py:30",
        note="21 sentence pairs in all; the split is not recorded. Same claim: 0.937 or more."
        " Opposite claim: up to 0.923.",
    ),
    Calibration(
        space_id=MEASURED_SPACE.id,
        purpose="min_similarity",
        value=0.63,
        day=date(2026, 12, 26),
        origin="measured",
        data_id="docs/phase-6-1-1-report.md",
        same_pairs=91,
        found=87,
        note="English question against English memory, two development sets. It removed 348 of"
        " 1057 notes. A filter that keeps useful notes, not a test for a match.",
    ),
    Calibration(
        space_id=MEASURED_SPACE.id,
        purpose="link",
        value=0.72,
        day=date(2026, 12, 28),
        origin="chosen",
        note="No development set measured it (memory/links.py:22).",
    ),
)
