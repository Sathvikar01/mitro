"""The wire format of each chat provider, so that one suite can test all adapters."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import httpx
from pydantic import SecretStr

from mitro.providers import anthropic_chat, sarvam
from mitro.providers.anthropic_chat import AnthropicChat
from mitro.providers.base import Limits
from mitro.providers.chat import Capabilities, ChatPrices, Message
from mitro.providers.sarvam_chat import SarvamChat

KEY = "key-that-must-stay-secret"
SECRET = "Meera hid the lamp"  # Stands for the words of a reader.
MESSAGES: list[Message] = [
    {"role": "system", "content": "Be short."},
    {"role": "user", "content": SECRET},
]
PRICES = ChatPrices("INR", input=Decimal(10), output=Decimal(25), cached=Decimal("0.25"))
_sleep = asyncio.sleep  # The tests replace the one that the retries use.


@dataclass
class Server:
    """Answers with the next item, and with the last one again when no more are left."""

    answers: list[Any]
    requests: list[httpx.Request] = field(default_factory=list)

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        answer = self.answers[min(len(self.requests), len(self.answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        if callable(answer):
            return await answer(request)
        if isinstance(answer, httpx.Response):
            return answer
        return httpx.Response(200, json=answer)

    def body(self, number: int = -1) -> dict[str, Any]:
        return json.loads(self.requests[number].content)


async def hang(request: httpx.Request) -> httpx.Response:
    await _sleep(30)
    raise AssertionError("The call did not stop.")


async def trickle(request: httpx.Request) -> httpx.Response:
    """Each read is quick, so only a limit for the whole reply can stop it."""

    class Slow(httpx.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            for _ in range(1000):
                yield b" "
                await _sleep(0.01)

    return httpx.Response(200, stream=Slow())


@dataclass(frozen=True)
class Wire:
    name: str
    adapter: type[SarvamChat] | type[AnthropicChat]
    client: Callable[..., httpx.AsyncClient]
    structured: bool
    finishes: dict[str, str]  # The word of the provider -> our word.
    wrong_shapes: list[Any]
    no_usage: dict[str, Any]

    def model(self, server: Server, **options: Any) -> SarvamChat | AnthropicChat:
        http = self.client("https://model.test", SecretStr(KEY), httpx.MockTransport(server))
        options.setdefault("capabilities", Capabilities(self.structured, None, 2000))
        options.setdefault("limits", Limits(seconds=5))
        return self.adapter(http, "asked-model", **options)

    def reply(self, text: str | None, finish: str = "complete", usage: Any = None) -> dict:
        word = next(theirs for theirs, ours in self.finishes.items() if ours == finish)
        return self.raw(text, word, self.usage(100, 20, 7) if usage is None else usage)

    def raw(self, text: str | None, word: str | None, usage: Any) -> dict[str, Any]:
        if self.name == "sarvam":
            choice = {"message": {"content": text}, "finish_reason": word}
            return {"model": "real-model", "choices": [choice], "usage": usage}
        blocks = [] if text is None else [{"type": "text", "text": text}]
        return {"model": "real-model", "content": blocks, "stop_reason": word, "usage": usage}

    def usage(self, everything: int, cached: int, output: int) -> dict[str, Any]:
        if self.name == "sarvam":
            details = {"cached_tokens": cached}
            return {
                "prompt_tokens": everything,
                "completion_tokens": output,
                "prompt_tokens_details": details,
            }
        return {
            "input_tokens": everything - cached,
            "cache_read_input_tokens": cached,
            "cache_creation_input_tokens": 0,
            "output_tokens": output,
        }


WIRES = [
    Wire(
        "sarvam",
        SarvamChat,
        sarvam.client,
        False,
        {"stop": "complete", "length": "cut", "content_filter": "refused", "tool_calls": "other"},
        [
            {},
            {"choices": []},
            {"choices": "x"},
            {"choices": [None]},
            {"choices": [{"message": None}]},
            {"choices": [{"message": {"content": [SECRET]}, "finish_reason": "stop"}]},
        ],
        {"completion_tokens": "7"},
    ),
    Wire(
        "anthropic",
        AnthropicChat,
        anthropic_chat.client,
        True,
        {
            "end_turn": "complete",
            "stop_sequence": "complete",
            "max_tokens": "cut",
            "model_context_window_exceeded": "cut",
            "refusal": "refused",
            "pause_turn": "other",
        },
        [
            {},
            {"type": "error", "error": {"type": "api_error", "message": SECRET}},
            {"content": SECRET, "stop_reason": "end_turn"},
            {"content": [SECRET], "stop_reason": "end_turn"},
            {"content": [{"type": "text", "text": None}], "stop_reason": "end_turn"},
        ],
        {"output_tokens": "7"},
    ),
]
