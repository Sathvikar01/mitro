"""Chat of Sarvam. It sends the same request as `mitro.ai.sarvam`, which production uses."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import httpx
from pydantic import BaseModel

from mitro.providers.base import Calls, HttpProvider, Limits, Usage, malformed, tokens
from mitro.providers.chat import (
    Capabilities,
    ChatPrices,
    Finish,
    Message,
    Reply,
    check,
    cost_of,
    finished,
)
from mitro.providers.sarvam import NAME, classify

_FINISH: dict[str, Finish] = {"stop": "complete", "length": "cut", "content_filter": "refused"}


class SarvamChat:
    provider = NAME

    def __init__(
        self,
        http: httpx.AsyncClient,
        model: str,
        *,
        capabilities: Capabilities | None = None,
        prices: ChatPrices | None = None,
        limits: Limits | None = None,
    ) -> None:
        capabilities = capabilities or Capabilities()
        if capabilities.structured_output:
            # Sarvam has a JSON mode, but in our test it broke Kannada: docs/audit.md, section 2.
            raise ValueError("The Sarvam adapter has no structured output.")
        self.model = model
        self.capabilities = capabilities
        self._prices = prices
        self._http = HttpProvider(self.provider, http, limits or Limits(), classify)

    async def chat[T: BaseModel](
        self,
        messages: Sequence[Message],
        calls: Calls,
        *,
        max_tokens: int,
        prompt_id: str | None = None,
        output: type[T] | None = None,
    ) -> Reply[T]:
        check(self.provider, self.capabilities, messages, max_tokens, output)
        body = {
            "model": self.model,
            "messages": list(messages),
            "temperature": 0.2,
            "max_tokens": max_tokens,
            # The docs say null turns reasoning off. Live tests show that only "none" does.
            "reasoning_effort": "none",
        }
        data, attempt = await self._http.post(
            "chat", self.model, "/v2/chat/completions", body, calls, prompt_id=prompt_id
        )
        attempt.usage = _usage(data.get("usage"))
        attempt.cost = cost_of(self._prices, attempt.usage)
        choices = data.get("choices")
        choice = choices[0] if isinstance(choices, list) and choices else None
        message = choice.get("message") if isinstance(choice, dict) else None
        if not isinstance(message, dict):
            raise malformed(self.provider, attempt)
        text = message.get("content")
        if text is None:
            text = ""
        if not isinstance(text, str):
            raise malformed(self.provider, attempt)
        finish = _FINISH.get(str(choice.get("finish_reason")), "other")
        if message.get("refusal"):
            finish = "refused"
        return finished(attempt, text, finish, data.get("model"), output)


def _usage(usage: Any) -> Usage:
    """`prompt_tokens` already has the cached part."""
    if not isinstance(usage, dict):
        return Usage()
    details = usage.get("prompt_tokens_details")
    return Usage(
        input_tokens=tokens(usage.get("prompt_tokens")),
        cached_tokens=tokens(details.get("cached_tokens")) if isinstance(details, dict) else None,
        output_tokens=tokens(usage.get("completion_tokens")),
    )
