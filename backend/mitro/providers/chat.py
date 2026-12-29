"""What the memory core may expect from one chat model. It names no provider and picks none."""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, Protocol, TypedDict

from pydantic import BaseModel

from mitro.providers.base import Attempt, Calls, Cost, ProviderError, Usage, malformed

Finish = Literal[
    "complete",
    "cut",  # A token limit stopped the reply. The end is missing, also when the text looks whole.
    "refused",
    "other",  # Not known, or not reported. Do not read it as complete.
]


class Message(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True, slots=True)
class Capabilities:
    """Facts about one model, from configuration. None: not known, so nothing is checked."""

    structured_output: bool = False  # The provider itself holds the reply to a schema.
    max_output_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class ChatPrices:
    """For one million tokens. They change, so they come from configuration."""

    currency: str
    input: Decimal
    output: Decimal
    cached: Decimal | None = None  # None: not known. A call that reads a cache has no known cost.


@dataclass(frozen=True, slots=True)
class Reply[T: BaseModel]:
    # Not in the repr: a reply can repeat private words.
    text: str = field(repr=False)  # Empty only when the reply was cut or refused.
    finish: Finish
    # Set exactly when a schema was asked for and the reply is complete.
    data: T | None = field(repr=False)
    model: str | None  # As the provider reports it. It can differ from the requested name.
    usage: Usage
    cost: Cost | None  # None: unknown. Never read it as free.


class ChatModel(Protocol):
    @property
    def provider(self) -> str: ...

    @property
    def model(self) -> str: ...

    @property
    def capabilities(self) -> Capabilities: ...

    async def chat[T: BaseModel](
        self,
        messages: Sequence[Message],
        calls: Calls,
        *,
        max_tokens: int,
        prompt_id: str | None = None,
        output: type[T] | None = None,
    ) -> Reply[T]:
        """One reply, or ProviderError. System messages come first; the last one is of the user."""
        ...


def check(
    provider: str,
    capabilities: Capabilities,
    messages: Sequence[Message],
    max_tokens: int,
    output: type[BaseModel] | None,
) -> None:
    """For an adapter, before the request: refuse what the model or the contract does not have."""
    roles = [message["role"] for message in messages]
    first = next((i for i, role in enumerate(roles) if role != "system"), len(roles))
    most = capabilities.max_output_tokens
    if (
        roles[-1:] != ["user"]
        or any(role not in ("user", "assistant") for role in roles[first:])
        or max_tokens < 1
        or (most is not None and max_tokens > most)
        or (output is not None and not capabilities.structured_output)
    ):
        raise ProviderError(provider, "chat", "unsupported")


def finished[T: BaseModel](
    attempt: Attempt, text: str, finish: Finish, model: Any, output: type[T] | None
) -> Reply[T]:
    """For an adapter, after it set the usage and cost of the attempt: check and wrap the reply."""
    if not text.strip() and finish not in ("cut", "refused"):
        raise malformed(attempt.provider, attempt)
    if not _can_store(text) or (output is not None and "\\u0000" in text):
        raise malformed(attempt.provider, attempt)
    data: T | None = None
    if output is not None and finish == "complete":
        # The error of pydantic quotes the reply, so ours starts outside of this block.
        with suppress(ValueError):
            data = output.model_validate_json(text)
        if data is None:
            raise malformed(attempt.provider, attempt)
    name = model if isinstance(model, str) and model else None
    return Reply(text, finish, data, name, attempt.usage, attempt.cost)


def _can_store(text: str) -> bool:
    """False for a NUL, which PostgreSQL refuses, and for half of a character pair."""
    return "\x00" not in text and not any("\ud800" <= c <= "\udfff" for c in text)


def cost_of(prices: ChatPrices | None, usage: Usage) -> Cost | None:
    """Without a report on the cache, all input has the full price: the cost is never too low."""
    if prices is None or usage.input_tokens is None or usage.output_tokens is None:
        return None
    cached = usage.cached_tokens or 0
    if cached > usage.input_tokens or (cached and prices.cached is None):
        return None
    amount = (
        (usage.input_tokens - cached) * prices.input
        + cached * (prices.cached or Decimal(0))
        + usage.output_tokens * prices.output
    )
    return Cost(amount / 1_000_000, prices.currency)
