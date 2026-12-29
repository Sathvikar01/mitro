"""Chat of Anthropic, the Messages API. Sources: docs/memory-phase-2a/llm-providers.md."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import httpx
from pydantic import BaseModel, SecretStr

from mitro.providers.base import (
    Calls,
    ErrorCode,
    HttpProvider,
    Limits,
    ProviderError,
    Usage,
    malformed,
    tokens,
)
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

API_VERSION = "2026-10-21"  # This version refuses `temperature`, so the request has none.
_FINISH: dict[str, Finish] = {
    "end_turn": "complete",
    "stop_sequence": "complete",
    "max_tokens": "cut",
    "model_context_window_exceeded": "cut",
    "refusal": "refused",
}
_ERRORS: dict[str, ErrorCode] = {
    "authentication_error": "auth",
    "permission_error": "auth",
    "rate_limit_error": "rate_limited",
    "api_error": "unavailable",
    "timeout_error": "unavailable",
    "overloaded_error": "unavailable",  # HTTP 529.
}
# The API answers 400 to these. Our own validation of the reply still holds them.
_NOT_SENT = frozenset(
    "minimum maximum exclusiveMinimum exclusiveMaximum multipleOf minItems maxItems "
    "uniqueItems".split()
)
_NO_FORM = frozenset(("oneOf", "not", "prefixItems", "patternProperties"))


def client(
    base_url: str, key: SecretStr, transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    headers = {"x-api-key": key.get_secret_value(), "anthropic-version": API_VERSION}
    return httpx.AsyncClient(base_url=base_url, headers=headers, transport=transport)


class AnthropicChat:
    provider = "anthropic"

    def __init__(
        self,
        http: httpx.AsyncClient,
        model: str,
        *,
        capabilities: Capabilities | None = None,
        prices: ChatPrices | None = None,
        limits: Limits | None = None,
    ) -> None:
        self.model = model
        self.capabilities = capabilities or Capabilities()
        self._prices = prices
        self._http = HttpProvider(self.provider, http, limits or Limits(), _classify)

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
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": [m for m in messages if m["role"] != "system"],
        }
        if system := "\n\n".join(m["content"] for m in messages if m["role"] == "system"):
            body["system"] = system
        if output is not None:
            schema = _schema(output)
            body["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
        data, attempt = await self._http.post(
            "chat", self.model, "/v1/messages", body, calls, prompt_id=prompt_id
        )
        attempt.usage, writes = _usage(data.get("usage"))
        # We ask for no cache, so a write has no price here. Then the cost is not known.
        attempt.cost = None if writes else cost_of(self._prices, attempt.usage)
        blocks, reason = data.get("content"), data.get("stop_reason")
        if not isinstance(blocks, list) or not all(isinstance(b, dict) for b in blocks):
            raise malformed(self.provider, attempt)
        # A block of thinking comes before the text. It is not a part of the reply.
        texts = [block.get("text") for block in blocks if block.get("type") == "text"]
        if reason == "schema_enforcement_failed" or not all(isinstance(t, str) for t in texts):
            raise malformed(self.provider, attempt)
        finish = _FINISH.get(str(reason), "other")
        return finished(attempt, "".join(texts), finish, data.get("model"), output)


def _usage(usage: Any) -> tuple[Usage, int]:
    """Also the tokens written to a cache. `input_tokens` has only the part outside of the cache,
    so without all three counts the full input is not known."""
    if not isinstance(usage, dict):
        return Usage(), 0
    names = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
    fresh, read, written = (tokens(usage.get(name)) for name in names)
    known = fresh is not None and read is not None and written is not None
    total = fresh + read + written if known else None
    return Usage(total, read, tokens(usage.get("output_tokens"))), written or 0


def _classify(status: int, body: Any) -> ErrorCode | None:
    error = body.get("error") if isinstance(body, dict) else None
    if not isinstance(error, dict):
        return None
    details = error.get("details")
    if isinstance(details, dict) and details.get("error_code") == "enforced_spend_limit_reached":
        return "rejected"  # It comes with 429, but it stays until the limit changes.
    return _ERRORS.get(str(error.get("type")))


def _schema(output: type[BaseModel]) -> dict[str, Any]:
    """The schema of pydantic in the form that the API takes. A type without such a form fails
    here: the API would refuse it, or always return an empty object for it."""
    whole = output.model_json_schema()
    definitions = whole.pop("$defs", {})

    def convert(node: Any, inside: tuple[str, ...]) -> Any:
        if not isinstance(node, dict):
            return node
        if ref := node.get("$ref"):
            name = ref.rsplit("/", 1)[-1]
            if name in inside:  # The type contains itself.
                raise ProviderError(AnthropicChat.provider, "chat", "unsupported")
            rest = {key: value for key, value in node.items() if key != "$ref"}
            return convert({**definitions[name], **rest}, (*inside, name))
        is_object = node.get("type") == "object"
        if _NO_FORM & node.keys() or (is_object and node.get("additionalProperties", False)):
            raise ProviderError(AnthropicChat.provider, "chat", "unsupported")
        new = {key: value for key, value in node.items() if key not in _NOT_SENT}
        if is_object:
            fields = node.get("properties", {})
            new["properties"] = {name: convert(field, inside) for name, field in fields.items()}
            new["additionalProperties"] = False
        if "items" in node:
            new["items"] = convert(node["items"], inside)
        for key in ("anyOf", "allOf"):
            if key in node:
                new[key] = [convert(part, inside) for part in node[key]]
        return new

    return convert(whole, ())
