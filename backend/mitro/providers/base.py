"""What each provider call shares: errors, usage, cost, deadline, retries. It names no provider."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from math import inf
from typing import Any, Literal

import httpx

Operation = Literal["chat", "embedding"]
ErrorCode = Literal[
    "timeout",  # One try took too long. The provider can still bill it.
    "out_of_time",  # The deadline of the request left no time to start.
    "network",
    "rate_limited",
    "unavailable",
    "auth",
    "rejected",  # The provider refused the request. The same request fails again.
    "unsupported",  # The model cannot do this. No request was sent.
    "bad_response",  # A reply came, but it does not have the promised shape.
]
_RETRYABLE: frozenset[ErrorCode] = frozenset(("timeout", "network", "rate_limited", "unavailable"))
MIN_SECONDS = 1.0  # With less time left, a call cannot end in time and is not started.


class ProviderError(Exception):
    """No usable result. The message has only fixed words, so it is safe to log and to show."""

    def __init__(self, provider: str, operation: Operation, code: ErrorCode) -> None:
        super().__init__(f"{provider} {operation}: {code}")
        self.provider = provider
        self.operation = operation
        self.code: ErrorCode = code

    @property
    def retryable(self) -> bool:
        """True: a later run can succeed with the same request."""
        return self.code in _RETRYABLE or self.code == "out_of_time"


@dataclass(frozen=True, slots=True)
class Usage:
    """None means that the provider did not report it. It never means zero."""

    input_tokens: int | None = None  # All input, with the cached part.
    cached_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class Cost:
    amount: Decimal
    currency: str  # ISO 4217. Amounts of two currencies are never added.


@dataclass(slots=True)
class Attempt:
    """One HTTP request, also a failed one. It holds no text of the user."""

    provider: str
    model: str
    operation: Operation
    number: int
    prompt_id: str | None = None
    status: Literal["ok", "error", "cancelled"] = "error"
    code: ErrorCode | None = None
    latency_ms: int = 0
    usage: Usage = field(default_factory=Usage)
    cost: Cost | None = None  # None: unknown. A failed try can still be billed.


@dataclass(slots=True)
class Calls:
    """The attempts of one request of the application, and the time when it must end."""

    ends_at: float | None = None  # On the clock of `time.monotonic`.
    attempts: list[Attempt] = field(default_factory=list)

    def seconds_left(self) -> float:
        return inf if self.ends_at is None else self.ends_at - time.monotonic()


@dataclass(frozen=True, slots=True)
class Limits:
    seconds: float = 30.0  # For one try.
    attempts: int = 2
    max_delay: float = 3.0


@dataclass(frozen=True, slots=True)
class HttpProvider:
    """Sends one JSON request with retries. The adapter gives the client, with its URL and key."""

    name: str
    http: httpx.AsyncClient
    limits: Limits = Limits()
    # For a provider that has its own meaning for a status. None: use the common meaning.
    classify: Callable[[int, Any], ErrorCode | None] = lambda status, body: None

    async def post(
        self,
        operation: Operation,
        model: str,
        path: str,
        body: Mapping[str, Any],
        calls: Calls,
        *,
        prompt_id: str | None = None,
    ) -> tuple[dict[str, Any], Attempt]:
        if not _can_send(body):
            raise ProviderError(self.name, operation, "unsupported")
        for number in range(1, self.limits.attempts + 1):
            left = calls.seconds_left()
            if left < MIN_SECONDS:
                raise ProviderError(self.name, operation, "out_of_time")
            seconds = min(self.limits.seconds, left)
            timeout = httpx.Timeout(seconds, connect=min(5, seconds))
            attempt = Attempt(self.name, model, operation, number, prompt_id)
            calls.attempts.append(attempt)
            started = time.monotonic()
            response: httpx.Response | None = None
            code: ErrorCode = "network"
            try:
                # The limit of httpx is for each read, so a slow reply could pass it many times.
                async with asyncio.timeout(seconds):
                    response = await self.http.post(path, json=dict(body), timeout=timeout)
                if response.is_success:
                    code = "bad_response"
                    data = response.json()
                    if isinstance(data, dict):
                        attempt.status = "ok"
                        return data, attempt
                else:
                    code = self._code(response)
            except (httpx.TimeoutException, TimeoutError):
                code = "timeout"
            except httpx.HTTPError:
                code = "network"
            except (ValueError, RecursionError):  # A very deep reply is not a ValueError.
                code = "bad_response"
            except asyncio.CancelledError:
                attempt.status = "cancelled"
                raise
            finally:
                attempt.latency_ms = round((time.monotonic() - started) * 1000)
                if attempt.status == "error":
                    attempt.code = code
            delay = _delay(response, self.limits.max_delay)
            if (
                code not in _RETRYABLE
                or delay is None
                or number == self.limits.attempts
                or calls.seconds_left() < delay + MIN_SECONDS
            ):
                raise ProviderError(self.name, operation, code)
            await asyncio.sleep(delay)
        raise ProviderError(self.name, operation, "out_of_time")

    def _code(self, response: httpx.Response) -> ErrorCode:
        try:
            body = response.json()
        except (ValueError, RecursionError):
            body = None
        status = response.status_code
        if own := self.classify(status, body):
            return own
        if status in (401, 403):
            return "auth"
        if status == 429:
            return "rate_limited"
        if status == 408 or status >= 500:
            return "unavailable"
        return "rejected"


def malformed(provider: str, attempt: Attempt) -> ProviderError:
    """For an adapter: the reply was HTTP 200 but its content is not usable. The cost stays."""
    attempt.status, attempt.code = "error", "bad_response"
    return ProviderError(provider, attempt.operation, "bad_response")


def tokens(value: Any) -> int | None:
    """A count that the provider reported. Another shape is the same as no report."""
    good = isinstance(value, int) and not isinstance(value, bool) and value >= 0
    return value if good else None


def _can_send(body: Mapping[str, Any]) -> bool:
    """False for half of a character pair, which has no UTF-8 form. No try is recorded for it."""
    try:
        json.dumps(body, ensure_ascii=False, allow_nan=False).encode()
    except (ValueError, RecursionError):
        return False
    return True


def _delay(response: httpx.Response | None, most: float) -> float | None:
    """None: the provider asks for more time than we have. An earlier try would only be refused."""
    asked = response.headers.get("retry-after") if response is not None else None
    if asked is None:
        return min(0.4 if response is None else 0.8, most)
    try:
        wait = float(asked)
    except ValueError:
        return min(0.8, most)
    if wait != wait:
        return min(0.8, most)
    return max(wait, 0.2) if wait <= most else None
