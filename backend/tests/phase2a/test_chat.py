"""One contract for all chat adapters, then what only one has. No real provider is called."""

from __future__ import annotations

import asyncio
import json
import logging
import time
import traceback
from decimal import Decimal
from typing import Annotated, Any, Literal

import httpx
import pytest
from chat_fakes import KEY, MESSAGES, PRICES, SECRET, WIRES, Server, Wire, hang, trickle
from pydantic import BaseModel, Field, SecretStr

from mitro.ai.sarvam import CallLog, SarvamClient
from mitro.config import Settings
from mitro.providers import base
from mitro.providers.base import Calls, Limits, ProviderError, Usage
from mitro.providers.chat import Capabilities, ChatPrices, Message, Reply, cost_of

SARVAM, ANTHROPIC = WIRES


class Verdict(BaseModel):
    says: Literal["yes", "no"]
    score: int = Field(ge=0, le=9)


GOOD = '{"says": "yes", "score": 3}'


@pytest.fixture(params=WIRES, ids=lambda wire: wire.name)
def wire(request: pytest.FixtureRequest) -> Wire:
    return request.param


@pytest.fixture(autouse=True)
def delays(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    seen: list[float] = []

    async def sleep(seconds: float) -> None:
        seen.append(seconds)

    monkeypatch.setattr(base.asyncio, "sleep", sleep)
    return seen


def ask(model: Any, calls: Calls | None = None, messages: Any = MESSAGES, **options: Any) -> Reply:
    options.setdefault("max_tokens", 300)
    return asyncio.run(model.chat(messages, calls or Calls(), **options))


def fail(model: Any, calls: Calls | None = None, **options: Any) -> ProviderError:
    """The error. No failure may show the key, the question or the reply."""
    calls = calls or Calls()
    with pytest.raises(ProviderError) as caught:
        ask(model, calls, **options)
    shown = "".join(traceback.format_exception(caught.value)) + repr(calls) + repr(vars(model))
    assert SECRET not in shown and KEY not in shown
    assert caught.value.__cause__ is None and caught.value.__context__ is None
    return caught.value


# The contract --------------------------------------------------------------------


def test_success(wire: Wire) -> None:
    server, calls = Server([wire.reply(" A lamp. ")]), Calls()
    reply = ask(wire.model(server, prices=PRICES), calls, prompt_id="dream_v3")
    assert (reply.text, reply.finish, reply.data) == (" A lamp. ", "complete", None)
    assert reply.model == "real-model"
    assert reply.usage == Usage(input_tokens=100, cached_tokens=20, output_tokens=7)
    assert reply.cost is not None and reply.cost.currency == "INR"
    assert reply.cost.amount == Decimal("0.00098")  # 80 * 10 + 20 * 0.25 + 7 * 25, for a million.
    (attempt,) = calls.attempts
    assert (attempt.provider, attempt.model) == (wire.name, "asked-model")
    assert (attempt.status, attempt.code, attempt.prompt_id) == ("ok", None, "dream_v3")
    assert (attempt.usage, attempt.cost) == (reply.usage, reply.cost)


def test_each_finish_has_one_meaning(wire: Wire) -> None:
    words = {**wire.finishes, "a_new_word": "other"}
    for theirs, ours in words.items():
        reply = ask(wire.model(Server([wire.raw("text", theirs, {})])))
        assert reply.finish == ours, theirs
    assert ask(wire.model(Server([wire.raw("text", None, {})]))).finish == "other"


@pytest.mark.parametrize("finish", ["cut", "refused"])
def test_an_empty_reply_with_a_reason_is_visible(wire: Wire, finish: str) -> None:
    reply = ask(wire.model(Server([wire.reply(None, finish)])))
    assert (reply.text, reply.finish) == ("", finish)


@pytest.mark.parametrize("text", [None, "", " \n"])
def test_an_empty_reply_without_a_reason_is_an_error(wire: Wire, text: str | None) -> None:
    calls = Calls()
    assert fail(wire.model(Server([wire.reply(text)]), prices=PRICES), calls).code == "bad_response"
    (attempt,) = calls.attempts  # It is paid, and the same request is not sent again.
    assert (attempt.status, attempt.code) == ("error", "bad_response")
    assert attempt.cost is not None and attempt.usage.output_tokens == 7


@pytest.mark.parametrize("body", [f'{{"text": "{SECRET}', f'["{SECRET}"]', "", "null"])
def test_a_reply_that_is_not_a_json_object(wire: Wire, body: str) -> None:
    server, calls = Server([httpx.Response(200, text=body)]), Calls()
    error = fail(wire.model(server), calls)
    assert error.code == "bad_response" and not error.retryable
    assert [a.code for a in calls.attempts] == ["bad_response"] and len(server.requests) == 1


def test_a_reply_with_another_shape(wire: Wire) -> None:
    for shape in wire.wrong_shapes:
        calls = Calls()
        assert fail(wire.model(Server([shape])), calls).code == "bad_response", shape
        assert calls.attempts[0].status == "error"


def test_usage_that_is_missing_is_not_zero(wire: Wire) -> None:
    for usage in ("x", [], wire.no_usage):
        reply = ask(wire.model(Server([wire.raw("A", None, usage)]), prices=PRICES))
        assert reply.usage == Usage(None, None, None) and reply.cost is None
    zero = ask(wire.model(Server([wire.reply("A", usage=wire.usage(0, 0, 0))]), prices=PRICES))
    assert zero.usage == Usage(0, 0, 0)
    assert zero.cost is not None and zero.cost.amount == 0


def test_a_cost_without_its_price_is_unknown(wire: Wire) -> None:
    assert ask(wire.model(Server([wire.reply("A")]))).cost is None
    partly = ChatPrices("INR", Decimal(10), Decimal(25))
    assert ask(wire.model(Server([wire.reply("A")]), prices=partly)).cost is None
    fresh = Server([wire.reply("A", usage=wire.usage(100, 0, 0))])
    cost = ask(wire.model(fresh, prices=partly)).cost
    assert cost is not None and cost.amount == Decimal("0.001")


@pytest.mark.parametrize(
    ("messages", "max_tokens"),
    [
        ([], 300),
        (MESSAGES[:1], 300),
        ([*MESSAGES, {"role": "assistant", "content": "I"}], 300),
        ([MESSAGES[1], *MESSAGES], 300),
        ([{"role": "tool", "content": "x"}, MESSAGES[1]], 300),
        (MESSAGES, 0),
        (MESSAGES, 2001),
    ],
)
def test_an_unsupported_request_is_not_sent(wire: Wire, messages: Any, max_tokens: int) -> None:
    server, calls = Server([wire.reply("A")]), Calls()
    error = fail(wire.model(server), calls, messages=messages, max_tokens=max_tokens)
    assert error.code == "unsupported" and not error.retryable
    assert server.requests == [] and calls.attempts == []


def test_a_model_without_structured_output_gets_no_request(wire: Wire) -> None:
    server = Server([wire.reply(GOOD)])
    model = wire.model(server, capabilities=Capabilities(structured_output=False))
    assert fail(model, output=Verdict).code == "unsupported"
    assert server.requests == []


@pytest.mark.parametrize(
    ("status", "code", "tries"),
    [
        (400, "rejected", 1),
        (401, "auth", 1),
        (403, "auth", 1),
        (429, "rate_limited", 2),
        (500, "unavailable", 2),
        (503, "unavailable", 2),
    ],
)
def test_an_error_of_the_provider(wire: Wire, status: int, code: str, tries: int) -> None:
    body = {"error": {"message": f"{SECRET} {KEY}", "code": SECRET, "type": SECRET}}
    server, calls = Server([httpx.Response(status, json=body)]), Calls()
    assert fail(wire.model(server), calls).code == code
    assert [a.code for a in calls.attempts] == [code] * tries == [code] * len(server.requests)


def test_a_retry_can_succeed(wire: Wire, delays: list[float]) -> None:
    busy = httpx.Response(429, headers={"retry-after": "2"})
    server, calls = Server([busy, wire.reply("A lamp.")]), Calls()
    assert ask(wire.model(server), calls).text == "A lamp."
    assert [(a.number, a.status) for a in calls.attempts] == [(1, "error"), (2, "ok")]
    assert delays == [2.0]
    assert server.requests[0].content == server.requests[1].content


def test_a_network_error(wire: Wire) -> None:
    calls = Calls()
    model = wire.model(Server([httpx.ConnectError(f"{SECRET} {KEY}")]))
    assert fail(model, calls).code == "network"
    assert [a.code for a in calls.attempts] == ["network"] * 2


@pytest.mark.parametrize("answer", [hang, trickle, httpx.ReadTimeout("slow")])
def test_a_slow_reply_is_a_timeout(wire: Wire, answer: Any) -> None:
    calls = Calls()
    model = wire.model(Server([answer]), limits=Limits(seconds=0.05), prices=PRICES)
    assert fail(model, calls).code == "timeout"
    assert [a.code for a in calls.attempts] == ["timeout"] * 2
    assert all(a.cost is None for a in calls.attempts)  # It can be billed. We do not know it.


def test_a_slow_trickle_stops_at_the_deadline(wire: Wire, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "MIN_SECONDS", 0.05)
    started = time.monotonic()
    calls = Calls(ends_at=started + 0.2)
    assert fail(wire.model(Server([trickle])), calls).code == "timeout"
    assert time.monotonic() - started < 2 and len(calls.attempts) == 1


def test_no_time_left(wire: Wire) -> None:
    server, calls = Server([wire.reply("A")]), Calls(ends_at=time.monotonic())
    assert fail(wire.model(server), calls).code == "out_of_time"
    assert server.requests == [] and calls.attempts == []


def test_cancellation_is_recorded_and_goes_on(wire: Wire) -> None:
    calls = Calls()

    async def go() -> Server:
        started = asyncio.Event()

        async def wait(request: httpx.Request) -> httpx.Response:
            started.set()
            return await hang(request)

        server = Server([wait])
        task = asyncio.create_task(wire.model(server).chat(MESSAGES, calls, max_tokens=300))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        return server

    assert len(asyncio.run(go()).requests) == 1
    assert [(a.status, a.code) for a in calls.attempts] == [("cancelled", None)]


def test_nothing_private_goes_to_the_log(wire: Wire, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    ask(wire.model(Server([wire.reply(SECRET)])))
    fail(wire.model(Server([httpx.Response(400, json={"error": {"message": SECRET}})])))
    assert SECRET not in caplog.text and KEY not in caplog.text


# Only Sarvam ---------------------------------------------------------------------


def test_sarvam_sends_what_production_sends() -> None:
    answer = SARVAM.reply("A lamp.", usage=SARVAM.usage(1000, 300, 200))
    old, new = Server([answer]), Server([answer])
    settings = Settings(_env_file=None, sarvam_api_key=SecretStr(KEY), chat_model="asked-model")
    http = httpx.AsyncClient(
        base_url="https://model.test",
        headers={"api-subscription-key": KEY},
        transport=httpx.MockTransport(old),
    )
    log = CallLog()
    text = asyncio.run(
        SarvamClient(settings, http).chat(
            [dict(m) for m in MESSAGES], log, prompt_version="p", max_tokens=300
        )
    )
    reply = ask(SARVAM.model(new, prices=PRICES))
    (before,), (after,) = old.requests, new.requests
    assert (after.method, after.url) == (before.method, before.url)
    assert after.content == before.content
    assert dict(after.headers) == dict(before.headers)
    row = log.rows[0]
    assert reply.text == text
    assert reply.usage == Usage(row["input_tokens"], row["cached_tokens"], row["output_tokens"])
    assert reply.cost is not None
    assert float(reply.cost.amount) == pytest.approx(row["cost_inr"])


def test_sarvam_without_a_report_on_the_cache_costs_the_full_price() -> None:
    usage = {"prompt_tokens": 100, "completion_tokens": 0}
    reply = ask(SARVAM.model(Server([SARVAM.reply("A", usage=usage)]), prices=PRICES))
    assert reply.usage == Usage(100, None, 0)
    assert reply.cost is not None and reply.cost.amount == Decimal("0.001")


def test_sarvam_shows_a_refusal_in_the_message() -> None:
    answer = SARVAM.reply(None)
    answer["choices"][0]["message"]["refusal"] = "No."
    assert ask(SARVAM.model(Server([answer]))).finish == "refused"


def test_sarvam_with_an_empty_balance_is_not_tried_again() -> None:
    server = Server([httpx.Response(429, json={"error": {"code": "insufficient_quota_error"}})])
    assert fail(SARVAM.model(server)).code == "rejected"
    assert len(server.requests) == 1


def test_sarvam_cannot_be_set_to_structured_output() -> None:
    with pytest.raises(ValueError, match="structured output"):
        SARVAM.model(Server([]), capabilities=Capabilities(structured_output=True))


# Only Anthropic ------------------------------------------------------------------


def test_anthropic_request() -> None:
    server = Server([ANTHROPIC.reply("A")])
    messages: list[Message] = [
        {"role": "system", "content": "One."},
        {"role": "system", "content": "Two."},
        {"role": "user", "content": "Q"},
        {"role": "assistant", "content": "A"},
        {"role": "user", "content": "Again"},
    ]
    ask(ANTHROPIC.model(server), messages=messages)
    assert server.body() == {
        "model": "asked-model",
        "max_tokens": 300,
        "messages": messages[2:],
        "system": "One.\n\nTwo.",
    }
    request = server.requests[0]
    assert request.url.path == "/v1/messages"
    assert request.headers["x-api-key"] == KEY
    assert request.headers["anthropic-version"] == "2026-10-21"
    ask(ANTHROPIC.model(server), messages=MESSAGES[1:])
    assert "system" not in server.body()


def test_anthropic_leaves_out_the_thinking() -> None:
    answer = ANTHROPIC.reply("A lamp")
    answer["content"].insert(0, {"type": "thinking", "thinking": SECRET, "signature": "s"})
    answer["content"].append({"type": "text", "text": " was hidden."})
    assert ask(ANTHROPIC.model(Server([answer]))).text == "A lamp was hidden."


def test_anthropic_counts_the_cache_apart() -> None:
    usage = {**ANTHROPIC.usage(100, 20, 7), "cache_creation_input_tokens": 50}
    reply = ask(ANTHROPIC.model(Server([ANTHROPIC.reply("A", usage=usage)]), prices=PRICES))
    assert reply.usage == Usage(150, 20, 7)
    assert reply.cost is None  # A write to the cache has its own price.
    partly = {"input_tokens": 80, "output_tokens": 7}
    reply = ask(ANTHROPIC.model(Server([ANTHROPIC.reply("A", usage=partly)]), prices=PRICES))
    assert reply.usage == Usage(None, None, 7) and reply.cost is None


@pytest.mark.parametrize(
    ("status", "error", "code", "tries"),
    [
        (529, {"type": "overloaded_error"}, "unavailable", 2),
        (400, {"type": "timeout_error"}, "unavailable", 2),
        (400, {"type": "authentication_error"}, "auth", 1),
        (402, {"type": "billing_error"}, "rejected", 1),
        (413, {"type": "request_too_large"}, "rejected", 1),
        (
            429,
            {
                "type": "rate_limit_error",
                "details": {"error_code": "enforced_spend_limit_reached"},
            },
            "rejected",
            1,
        ),
    ],
)
def test_anthropic_errors(status: int, error: dict, code: str, tries: int) -> None:
    server = Server([httpx.Response(status, json={"type": "error", "error": error})])
    assert fail(ANTHROPIC.model(server)).code == code
    assert len(server.requests) == tries


def test_anthropic_structured_output() -> None:
    server = Server([ANTHROPIC.reply(GOOD)])
    reply = ask(ANTHROPIC.model(server), output=Verdict)
    assert reply.data == Verdict(says="yes", score=3) and reply.text == GOOD
    form = server.body()["output_config"]["format"]
    assert form["type"] == "json_schema"
    assert form["schema"]["additionalProperties"] is False
    assert form["schema"]["required"] == ["says", "score"]
    assert form["schema"]["properties"]["score"] == {"title": "Score", "type": "integer"}


@pytest.mark.parametrize(
    "text", [SECRET, "{", f'{{"says": "{SECRET}", "score": 3}}', '{"says": "yes", "score": 10}']
)
def test_structured_output_that_is_not_valid(text: str) -> None:
    calls = Calls()
    model = ANTHROPIC.model(Server([ANTHROPIC.reply(text)]), prices=PRICES)
    assert fail(model, calls, output=Verdict).code == "bad_response"
    assert calls.attempts[0].status == "error" and calls.attempts[0].cost is not None


@pytest.mark.parametrize("finish", ["cut", "refused", "other"])
def test_structured_output_that_is_not_complete_has_no_data(finish: str) -> None:
    """Also when the JSON is valid: a list can end early and still look whole."""
    reply = ask(ANTHROPIC.model(Server([ANTHROPIC.reply(GOOD, finish)])), output=Verdict)
    assert reply.data is None and reply.finish == finish


def test_anthropic_could_not_hold_the_schema() -> None:
    answer = ANTHROPIC.raw(GOOD, "schema_enforcement_failed", {})
    assert fail(ANTHROPIC.model(Server([answer])), output=Verdict).code == "bad_response"


class Item(BaseModel):
    minimum: int = Field(gt=0)  # The name of a field is not a rule of the schema.
    note: str | None


class Items(BaseModel):
    first: Item
    rest: list[Item] = Field(max_length=5)


class Tree(BaseModel):
    parts: list[Tree]


class Free(BaseModel):
    words: dict[str, str]


def test_anthropic_gets_a_schema_that_it_accepts() -> None:
    text = '{"first": {"minimum": 1, "note": null}, "rest": []}'
    server = Server([ANTHROPIC.reply(text)])
    ask(ANTHROPIC.model(server), output=Items)
    schema = server.body()["output_config"]["format"]["schema"]
    item = schema["properties"]["rest"]["items"]
    assert item["properties"]["minimum"] == {"title": "Minimum", "type": "integer"}
    assert item["additionalProperties"] is False and item == schema["properties"]["first"]
    sent = json.dumps(schema)
    assert not any(word in sent for word in ("$ref", "$defs", "maxItems", "exclusiveMinimum"))


@pytest.mark.parametrize("output", [Tree, Free])
def test_a_type_that_anthropic_cannot_take_is_not_sent(output: type[BaseModel]) -> None:
    server = Server([ANTHROPIC.reply("{}")])
    assert fail(ANTHROPIC.model(server), output=output).code == "unsupported"
    assert server.requests == []


class Choice(BaseModel):
    one: Annotated[Red | Blue, Field(discriminator="name")]


class Red(BaseModel):
    name: Literal["red"]


class Blue(BaseModel):
    name: Literal["blue"]


class Outer(BaseModel):
    maybe: Red | None = None


def test_anthropic_refuses_one_of_and_closes_an_optional_object() -> None:
    server = Server([ANTHROPIC.reply("{}")])
    assert fail(ANTHROPIC.model(server), output=Choice).code == "unsupported"
    assert server.requests == []
    ask(ANTHROPIC.model(server), output=Outer)
    parts = server.body()["output_config"]["format"]["schema"]["properties"]["maybe"]["anyOf"]
    assert [part.get("additionalProperties") for part in parts] == [False, None]


def test_more_cached_than_input_has_no_cost() -> None:
    prices = ChatPrices("INR", Decimal(1), Decimal(1), Decimal(1))
    assert cost_of(prices, Usage(10, 11, 1)) is None
    assert cost_of(prices, Usage(10, 10, 1)) is not None


def test_text_that_cannot_be_sent_is_not_sent(wire: Wire) -> None:
    server, calls = Server([]), Calls()
    messages = [{"role": "user", "content": f"{SECRET} \ud800"}]
    assert fail(wire.model(server), calls, messages=messages).code == "unsupported"
    assert server.requests == [] and calls.attempts == []


@pytest.mark.parametrize("bad", ["\x00", "\ud800"])
def test_text_that_cannot_be_stored_is_no_reply(wire: Wire, bad: str) -> None:
    # `content=` with ASCII escapes: the character arrives as a real provider could send it.
    body = json.dumps(wire.reply(f"yes{bad}"))
    assert fail(wire.model(Server([httpx.Response(200, content=body)]))).code == "bad_response"


def test_a_nul_inside_of_structured_output_is_no_reply() -> None:
    server = Server([ANTHROPIC.reply('{"first": {"minimum": 1, "note": "a\\u0000"}, "rest": []}')])
    assert fail(ANTHROPIC.model(server), output=Items).code == "bad_response"


def test_a_reply_does_not_show_its_text(wire: Wire) -> None:
    assert SECRET not in repr(ask(wire.model(Server([wire.reply(SECRET)]))))
