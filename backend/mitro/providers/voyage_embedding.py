"""Embeddings of Voyage AI (https://docs.voyageai.com/reference/embeddings-api)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

import httpx
from pydantic import SecretStr

from mitro.providers.base import Calls, Cost, HttpProvider, Limits, malformed
from mitro.providers.embedding import Recipe, Role, Space, Vector, finish, prepare

NAME = "voyage"
# The service puts its own words before the text for each type.
RECIPE = Recipe(query_type="query", document_type="document")


def voyage_space(model: str, version: str, dimensions: int) -> Space:
    return Space(NAME, model, version, dimensions, normalised=True, recipe=RECIPE)


def client(
    base_url: str, key: SecretStr, transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    headers = {"authorization": f"Bearer {key.get_secret_value()}"}
    return httpx.AsyncClient(base_url=base_url, headers=headers, transport=transport)


@dataclass(frozen=True, slots=True)
class VoyageEmbedder:
    http: httpx.AsyncClient
    space: Space
    price: Cost | None = None  # For a million input tokens. Free tokens are not known here.
    max_texts: int = 1000  # As documented. The limit on the tokens of a call depends on the model.
    limits: Limits = field(default_factory=Limits)

    def __post_init__(self) -> None:
        space = self.space
        if space != voyage_space(space.model, space.version, space.dimensions):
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
        body = {
            "model": self.space.model,
            "input": final,
            "input_type": self.space.recipe.input_type(role),
            "output_dimension": self.space.dimensions,
            # By default a long text is cut without an error, and its vector misses the end.
            "truncation": False,
        }
        http = HttpProvider(NAME, self.http, self.limits)
        data, attempt = await http.post(
            "embedding", self.space.model, "/v1/embeddings", body, calls
        )
        vectors = finish(self.space, data, attempt, len(final), self.price)
        if data.get("model") not in (None, self.space.model):
            raise malformed(NAME, attempt)  # Vectors of another model are of another space.
        return vectors
