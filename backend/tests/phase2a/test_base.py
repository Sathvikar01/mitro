"""The rules that all provider calls share, without an adapter."""

from __future__ import annotations

import asyncio
import time

import httpx
import pytest

from mitro.providers import base
from mitro.providers.base import Calls, HttpProvider, Limits, ProviderError


def run(answer, limits: Limits | None = None, calls: Calls | None = None, **options):
    """The result or the error, and the calls."""
    calls = calls or Calls()

    async def go():
        async with httpx.AsyncClient(
            base_url="https://model.test", transport=httpx.MockTransport(answer)
        ) as http:
            provider = HttpProvider("some", http, limits or Limits(), **options)
            return await provider.post("chat", "m", "/x", {"a": 1}, calls, prompt_id="p")

    try:
        return asyncio.run(go()), calls
    except ProviderError as error:
        return error, calls


@pytest.fixture
def delays(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    seen: list[float] = []

    async def sleep(seconds: float) -> None:
        seen.append(seconds)

    monkeypatch.setattr(base.asyncio, "sleep", sleep)
    return seen


@pytest.mark.parametrize(
    ("status", "code", "tries"),
    [
        (400, "rejected", 1),
        (401, "auth", 1),
        (403, "auth", 1),
        (404, "rejected", 1),
        (302, "rejected", 1),
        (408, "unavailable", 2),
        (429, "rate_limited", 2),
        (500, "unavailable", 2),
        (529, "unavailable", 2),
    ],
)
def test_a_status_has_one_meaning(delays, status: int, code: str, tries: int) -> None:
    error, calls = run(lambda request: httpx.Response(status, text="not json"))
    assert isinstance(error, ProviderError) and error.code == code
    assert [a.code for a in calls.attempts] == [code] * tries
    assert [a.number for a in calls.attempts] == list(range(1, tries + 1))
    assert len(delays) == tries - 1


@pytest.mark.parametrize(
    ("header", "delay"),
    [("2", 2.0), ("0", 0.2), ("nan", 0.8), ("Wed, 21 Oct 2026 07:28:00 GMT", 0.8)],
)
def test_retry_after_is_kept_within_limits(delays, header: str, delay: float) -> None:
    run(lambda request: httpx.Response(429, headers={"retry-after": header}))
    assert delays == [delay]


def test_no_retry_when_the_delay_passes_the_deadline(delays) -> None:
    calls = Calls(ends_at=time.monotonic() + 2.5)
    error, _ = run(lambda r: httpx.Response(429, headers={"retry-after": "2"}), calls=calls)
    assert error.code == "rate_limited" and error.retryable
    assert len(calls.attempts) == 1 and delays == []


def test_no_time_left_sends_nothing() -> None:
    sent = []
    error, calls = run(sent.append, calls=Calls(ends_at=time.monotonic() + 0.5))
    assert error.code == "out_of_time" and error.retryable
    assert sent == [] and calls.attempts == []


def test_a_short_limit_for_one_try_is_not_a_missed_deadline() -> None:
    result, _ = run(lambda request: httpx.Response(200, json={}), Limits(seconds=0.5))
    assert not isinstance(result, ProviderError)


def test_a_dead_host_does_not_use_all_the_time() -> None:
    seen = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request.extensions["timeout"])
        return httpx.Response(200, json={})

    run(answer)
    assert seen[0]["connect"] == 5 and seen[0]["read"] == 30


def test_the_meaning_of_the_adapter_comes_first(delays) -> None:
    error, calls = run(
        lambda request: httpx.Response(429, json={"why": "empty"}),
        classify=lambda status, body: "rejected" if body == {"why": "empty"} else None,
    )
    assert error.code == "rejected" and len(calls.attempts) == 1


def test_an_attempt_keeps_the_names_and_the_time() -> None:
    _, calls = run(lambda request: httpx.Response(200, json={}))
    (attempt,) = calls.attempts
    assert (attempt.provider, attempt.model, attempt.prompt_id) == ("some", "m", "p")
    assert attempt.status == "ok" and attempt.code is None and attempt.latency_ms >= 0
    assert attempt.cost is None and attempt.usage.input_tokens is None


def test_a_longer_wait_than_ours_ends_the_call(delays) -> None:
    error, calls = run(lambda request: httpx.Response(429, headers={"retry-after": "60"}))
    assert error.code == "rate_limited" and error.retryable
    assert len(calls.attempts) == 1 and delays == []


def test_the_wait_after_a_network_error_is_short(delays) -> None:
    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route")

    run(broken)
    assert delays == [0.4]


def test_the_latency_is_in_milliseconds() -> None:
    async def answer(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.1)
        return httpx.Response(200, json={})

    _, calls = run(answer)
    assert 80 <= calls.attempts[0].latency_ms < 5000


@pytest.mark.parametrize(("status", "code"), [(200, "bad_response"), (400, "rejected")])
def test_a_very_deep_reply_is_an_ordinary_error(status: int, code: str) -> None:
    error, calls = run(lambda request: httpx.Response(status, text="[" * 200_000))
    assert isinstance(error, ProviderError) and error.code == code
    assert [a.code for a in calls.attempts] == [code]
