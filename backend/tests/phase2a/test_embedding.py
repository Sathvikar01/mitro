"""The contract of the embedders. No request leaves the process, so this proves no live service."""

import asyncio
import json
import math
import time
from collections.abc import Callable
from dataclasses import astuple, dataclass, replace
from datetime import date
from decimal import Decimal
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from mitro.ai.sarvam import CallLog, SarvamClient
from mitro.config import Settings
from mitro.providers import embedding as e
from mitro.providers import sarvam as sarvam_shared
from mitro.providers import sarvam_embedding as sarvam
from mitro.providers import voyage_embedding as voyage
from mitro.providers.base import Calls, Cost, Limits, ProviderError

KEY = "key-that-must-not-show"
SECRET = "Alice told me about her illness"
PRICE = Cost(Decimal("2"), "INR")
SIZE = 4
DAY = date(2026, 12, 29)
Handler = Callable[[httpx.Request], Any]


@dataclass(frozen=True)
class Kind:
    space: e.Space
    build: Callable[..., Any]
    http: Callable[..., Any]
    path: str
    header: tuple[str, str]


KINDS = {
    "sarvam": Kind(
        sarvam.sarvam_space("model-a", "v1", SIZE),
        sarvam.SarvamEmbedder,
        sarvam_shared.client,
        "/v2/embeddings",
        ("api-subscription-key", KEY),
    ),
    "voyage": Kind(
        voyage.voyage_space("model-a", "v1", SIZE),
        voyage.VoyageEmbedder,
        voyage.client,
        "/v1/embeddings",
        ("authorization", f"Bearer {KEY}"),
    ),
}


@pytest.fixture(params=KINDS)
def kind(request: pytest.FixtureRequest) -> Kind:
    return KINDS[request.param]


def unit(place: int, size: int = SIZE) -> list[float]:
    return [1.0 if i == place else 0.0 for i in range(size)]


def item(index: Any, values: Any) -> dict[str, Any]:
    return {"object": "embedding", "index": index, "embedding": values}


def good(*items: Any, **more: Any) -> httpx.Response:
    body = {"data": list(items), "model": "model-a", "usage": {"total_tokens": 500_000}} | more
    return httpx.Response(200, content=json.dumps(body))  # Unlike `json=`, this can send NaN.


def run(
    kind: Kind,
    answer: Handler | httpx.Response,
    texts: list[str],
    role: Any = "document",
    calls: Calls | None = None,
    limits: Limits = Limits(max_delay=0),
    titles: list[str | None] | None = None,
    **options: Any,
) -> tuple[list[e.Vector] | ProviderError, list[httpx.Request], Calls]:
    """The result or the error, the requests, and the attempts."""
    requests: list[httpx.Request] = []
    calls = calls or Calls()

    async def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if isinstance(answer, httpx.Response):
            return answer
        reply = answer(request)
        return await reply if asyncio.iscoroutine(reply) else reply

    async def go() -> Any:
        http = kind.http("https://provider.test", SecretStr(KEY), httpx.MockTransport(handle))
        embedder = kind.build(http, kind.space, limits=limits, **options)
        async with http:
            try:
                return await embedder.embed(texts, role, calls, titles=titles)
            except ProviderError as error:
                return error

    return asyncio.run(go()), requests, calls


def code_of(result: Any) -> str:
    assert isinstance(result, ProviderError), result
    return result.code


# Both adapters --------------------------------------------------------------------------------


def test_vectors_come_in_the_order_of_the_texts(kind: Kind) -> None:
    answer = good(item(2, unit(2)), item(0, unit(0)), item(1, unit(1)))
    result, requests, calls = run(kind, answer, ["a", "b", "c"], price=PRICE)
    assert [list(v.values) for v in result] == [unit(0), unit(1), unit(2)]
    assert {v.space for v in result} == {kind.space}
    (request,) = requests
    assert (request.method, request.url.path) == ("POST", kind.path)
    assert request.headers[kind.header[0]] == kind.header[1]
    (attempt,) = calls.attempts
    assert (attempt.status, attempt.code, attempt.usage.input_tokens) == ("ok", None, 500_000)
    assert attempt.cost == Cost(Decimal("1"), "INR")


@pytest.mark.parametrize(
    "items",
    [
        [item(0, unit(0))],
        [item(0, unit(0)), item(1, unit(1)), item(2, unit(2))],
        [item(0, unit(0)), item(0, unit(1))],
        [item(0, unit(0)), item(2, unit(1))],
        [item(-1, unit(0)), item(0, unit(1))],
        [item(False, unit(0)), item(True, unit(1))],
        [item("0", unit(0)), item("1", unit(1))],
        [{"embedding": unit(0)}, {"embedding": unit(1)}],
        [item(0, unit(0)), item(1, unit(1, 3))],
        [item(0, unit(0)), item(1, unit(1, 5))],
        [item(0, unit(0)), item(1, [])],
        [item(0, unit(0)), item(1, None)],
        [item(0, unit(0)), item(1, "AACAPw==")],
        [item(0, unit(0)), item(1, [math.nan, 0, 0, 1])],
        [item(0, unit(0)), item(1, [math.inf, 0, 0, 0])],
        [item(0, unit(0)), item(1, [10**400, 0, 0, 0])],
        [item(0, unit(0)), item(1, [True, 0, 0, 0])],
        [item(0, unit(0)), item(1, ["1", 0, 0, 0])],
        [item(0, unit(0)), item(1, [0, 0, 0, 0])],
        [item(0, unit(0)), item(1, [0.5, 0, 0, 0])],
        [item(0, unit(0)), "text"],
    ],
)
def test_one_bad_vector_refuses_the_whole_reply_and_keeps_its_cost(
    kind: Kind, items: list[Any]
) -> None:
    result, requests, calls = run(kind, good(*items), [SECRET, "b"], price=PRICE)
    assert code_of(result) == "bad_response"
    assert len(requests) == 1
    (attempt,) = calls.attempts
    assert (attempt.status, attempt.code) == ("error", "bad_response")
    assert attempt.cost == Cost(Decimal("1"), "INR")


@pytest.mark.parametrize("content", ["{", "[]", "null", "{}", '{"data": {}}', '{"usage": 3}'])
def test_a_reply_of_another_shape_is_an_error(kind: Kind, content: str) -> None:
    result, requests, _ = run(kind, httpx.Response(200, content=content), ["a"])
    assert code_of(result) == "bad_response"
    assert len(requests) == 1


@pytest.mark.parametrize("usage", [None, {}, {"total_tokens": None}, {"total_tokens": True}, 7])
def test_unknown_usage_is_not_zero(kind: Kind, usage: Any) -> None:
    result, _, calls = run(kind, good(item(0, unit(0)), usage=usage), ["a"], price=PRICE)
    assert len(result) == 1
    assert (calls.attempts[0].usage.input_tokens, calls.attempts[0].cost) == (None, None)


def test_without_a_price_the_cost_is_unknown(kind: Kind) -> None:
    _, _, calls = run(kind, good(item(0, unit(0))), ["a"])
    assert calls.attempts[0].usage.input_tokens == 500_000
    assert calls.attempts[0].cost is None


def test_no_texts_need_no_request(kind: Kind) -> None:
    assert run(kind, good(), [])[:2] == ([], [])


def test_more_texts_than_the_limit_are_refused_before_a_request(kind: Kind) -> None:
    result, requests, calls = run(kind, good(), ["a", "b", "c"], max_texts=2)
    assert code_of(result) == "unsupported"
    assert (requests, calls.attempts) == ([], [])


@pytest.mark.parametrize("texts", [["a", " "], [""], "one text"])
def test_texts_that_cannot_have_a_vector_are_a_mistake_of_the_caller(kind: Kind, texts) -> None:
    with pytest.raises(ValueError, match="texts that are not empty"):
        run(kind, good(), texts)


def test_a_wrong_role_and_missing_titles_are_mistakes_of_the_caller(kind: Kind) -> None:
    with pytest.raises(ValueError, match="role"):
        run(kind, good(), ["a"], role="passage")
    with pytest.raises(ValueError, match="title"):
        run(kind, good(), ["a", "b"], titles=["one"])


@pytest.mark.parametrize(
    ("status", "code", "requests_sent"),
    [
        (400, "rejected", 1),
        (401, "auth", 1),
        (403, "auth", 1),
        (429, "rate_limited", 2),
        (500, "unavailable", 2),
        (503, "unavailable", 2),
    ],
)
def test_errors_of_the_provider_show_no_text_and_no_key(
    kind: Kind, status: int, code: str, requests_sent: int
) -> None:
    echo = httpx.Response(status, json={"detail": f"{SECRET} {KEY}", "error": {"code": SECRET}})
    result, requests, calls = run(kind, echo, [SECRET])
    assert code_of(result) == code
    assert len(requests) == len(calls.attempts) == requests_sent
    shown = f"{result} {result!r} {result.__context__!r} {result.__cause__!r} {calls!r}"
    assert SECRET not in shown
    assert KEY not in shown


def test_an_unusable_reply_does_not_travel_with_the_error(kind: Kind) -> None:
    result, _, calls = run(kind, good(item(0, [SECRET] * SIZE)), [SECRET])
    assert result.__context__ is None and result.__cause__ is None
    assert SECRET not in f"{result!r} {calls!r}"


def test_a_second_try_can_succeed(kind: Kind) -> None:
    replies = iter([httpx.Response(503), good(item(0, unit(0)))])
    result, requests, calls = run(kind, lambda _: next(replies), ["a"])
    assert len(result) == 1
    assert [a.status for a in calls.attempts] == ["error", "ok"]
    assert requests[0].content == requests[1].content


def test_a_timeout_and_a_lost_connection_are_told_apart(kind: Kind) -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("late", request=request)

    def lost(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("gone", request=request)

    assert code_of(run(kind, slow, ["a"])[0]) == "timeout"
    assert code_of(run(kind, lost, ["a"])[0]) == "network"


def test_a_reply_that_never_ends_stops_at_the_limit(kind: Kind) -> None:
    async def never() -> httpx.Response:
        await asyncio.sleep(60)
        raise AssertionError

    result, _, calls = run(kind, lambda _: never(), ["a"], limits=Limits(1.0, 1, 0))
    assert code_of(result) == "timeout"
    assert calls.attempts[0].cost is None


def test_after_the_deadline_no_request_starts(kind: Kind) -> None:
    result, requests, _ = run(kind, good(), ["a"], calls=Calls(ends_at=time.monotonic()))
    assert code_of(result) == "out_of_time"
    assert requests == []


def test_a_cancelled_call_stays_cancelled(kind: Kind) -> None:
    calls = Calls()

    async def go() -> None:
        started = asyncio.Event()

        async def handle(request: httpx.Request) -> httpx.Response:
            started.set()
            await asyncio.sleep(60)
            raise AssertionError

        http = kind.http(
            "https://provider.test", SecretStr(KEY), transport=httpx.MockTransport(handle)
        )
        async with http:
            task = asyncio.create_task(kind.build(http, kind.space).embed(["a"], "query", calls))
            await started.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

    asyncio.run(go())
    assert [a.status for a in calls.attempts] == ["cancelled"]


def test_an_adapter_refuses_a_space_that_it_does_not_make(kind: Kind) -> None:
    for other in (
        replace(kind.space, provider="other"),
        replace(kind.space, normalised=False),
        replace(kind.space, recipe=e.Recipe(query_prefix="q: ", document_prefix="d: ")),
    ):
        with pytest.raises(ValueError, match="this adapter"):
            kind.build(kind.http("https://provider.test", SecretStr(KEY)), other)


# Each adapter ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("role", "titles", "final"),
    [
        ("document", None, "title: none | text: {title} she waits"),
        ("document", ["Chapter {text}"], "title: Chapter {text} | text: {title} she waits"),
        ("document", [""], "title:  | text: {title} she waits"),
        ("query", None, "task: search result | query: {title} she waits"),
    ],
)
def test_sarvam_sends_the_same_body_as_production(role: Any, titles: Any, final: str) -> None:
    kind = KINDS["sarvam"]
    answer = good(item(0, unit(0, 768)))
    old: list[httpx.Request] = []

    async def production() -> None:
        def handle(request: httpx.Request) -> httpx.Response:
            old.append(request)
            return answer

        settings = Settings.model_construct(
            embedding_model="model-a", sarvam_api_key=SecretStr(KEY), sarvam_base_url="https://x"
        )
        transport = httpx.MockTransport(handle)
        async with httpx.AsyncClient(base_url="https://x", transport=transport) as http:
            await SarvamClient(settings, http).embed([final], CallLog())

    asyncio.run(production())
    kind = replace(kind, space=replace(kind.space, dimensions=768))
    _, new, _ = run(kind, answer, ["{title} she waits"], role=role, titles=titles)
    assert new[0].content == old[0].content
    assert new[0].url.path == old[0].url.path


def test_sarvam_has_no_place_for_the_title_of_a_question() -> None:
    result, requests, _ = run(KINDS["sarvam"], good(), ["a"], role="query", titles=["one"])
    assert (code_of(result), requests) == ("unsupported", [])


@pytest.mark.parametrize("role", ["document", "query"])
def test_voyage_names_the_type_and_the_size_and_never_cuts_a_text(role: Any) -> None:
    _, (request,), _ = run(KINDS["voyage"], good(item(0, unit(0))), ["she waits"], role=role)
    assert json.loads(request.content) == {
        "model": "model-a",
        "input": ["she waits"],
        "input_type": role,
        "output_dimension": SIZE,
        "truncation": False,
    }


def test_voyage_has_no_place_for_a_title() -> None:
    result, requests, _ = run(KINDS["voyage"], good(), ["a"], titles=["one"])
    assert (code_of(result), requests) == ("unsupported", [])


def test_voyage_vectors_of_another_model_are_refused() -> None:
    result, _, calls = run(KINDS["voyage"], good(item(0, unit(0)), model="model-b"), ["a"])
    assert code_of(result) == "bad_response"
    assert calls.attempts[0].status == "error"


# Spaces and comparison ------------------------------------------------------------------------

SPACE = e.Space("p", "m", "v1", 2, True, e.Recipe("q: ", "d: "))
OTHERS = [
    replace(SPACE, provider="p2"),
    replace(SPACE, model="m2"),
    replace(SPACE, version="v2"),
    replace(SPACE, normalised=False),
    replace(SPACE, recipe=e.Recipe("q2: ", "d: ")),
    replace(SPACE, recipe=e.Recipe("q: ", "d2: ")),
    replace(SPACE, recipe=e.Recipe("q: ", "d: ", "query")),
    replace(SPACE, recipe=e.Recipe("q: ", "d: ", None, "query")),
]


def test_the_id_is_stable_and_has_every_part() -> None:
    # A changed id makes stored vectors unreadable, so a change of this text must be on purpose.
    assert SPACE.id == "p/m/v1/2/3aeb7c122c4b636a"
    assert sarvam.MEASURED_SPACE.id == "sarvam/embeddinggemma-2/v1/768/7fbef91666facfa7"
    ids = {space.id for space in [SPACE, replace(SPACE, dimensions=3), *OTHERS]}
    assert len(ids) == len(OTHERS) + 2
    slashes = [replace(SPACE, provider="a/b", model="c"), replace(SPACE, provider="a", model="b/c")]
    assert slashes[0].id != slashes[1].id
    assert len(astuple(SPACE)) == 6  # A new part must also come into `OTHERS`.


@pytest.mark.parametrize("other", OTHERS)
def test_vectors_of_two_spaces_give_an_error_and_no_number(other: e.Space) -> None:
    a, b = e.Vector(SPACE, (1.0, 0.0)), e.Vector(other, (1.0, 0.0))
    with pytest.raises(e.SpaceMismatch):
        e.similarity(a, b)
    with pytest.raises(e.SpaceMismatch):
        e.is_match(a, b, "link", [])


def test_similarity_is_the_cosine() -> None:
    a = e.Vector(SPACE, (0.6, 0.8))
    assert e.similarity(a, a) == pytest.approx(1)
    assert e.similarity(a, e.Vector(SPACE, (-0.6, -0.8))) == pytest.approx(-1)
    assert e.similarity(a, e.Vector(SPACE, (1.0, 0.0))) == pytest.approx(0.6)
    free = replace(SPACE, normalised=False)
    tiny, large = e.Vector(free, (1e-200, 0.0)), e.Vector(free, (1e150, 1e150))
    assert e.similarity(tiny, large) == pytest.approx(math.sqrt(0.5))


def test_the_length_has_a_stated_tolerance_and_numbers_do_not_show() -> None:
    rounded = e.Vector(SPACE, (0.6004, 0.8))
    assert "0.6004" not in repr(rounded)
    with pytest.raises(e.InvalidVector, match="not normalised"):
        e.Vector(SPACE, (0.61, 0.8))
    e.Vector(replace(SPACE, normalised=False), (3, 4))
    with pytest.raises(e.InvalidVector, match="not finite"):
        e.Vector(replace(SPACE, normalised=False), (1.7e308, 1.7e308))


# Thresholds -----------------------------------------------------------------------------------


def pairs(same: list[float], different: list[float], space: e.Space = SPACE) -> list[e.Pair]:
    return [e.Pair(space.id, s, True) for s in same] + [
        e.Pair(space.id, s, False) for s in different
    ]


def calibrate(found: list[e.Pair], rate: float = 0.05) -> e.Calibration:
    return e.calibrate(SPACE, "same_claim", found, max_false_rate=rate, data_id="set-1", day=DAY)


def test_a_threshold_comes_with_its_counts_and_its_bound() -> None:
    record = calibrate(pairs([0.95] * 19 + [0.5], [i / 100 for i in range(59)]))
    assert record.value == pytest.approx(0.58) and record.value > 0.58
    assert (record.same_pairs, record.different_pairs) == (20, 59)
    assert (record.found, record.false_matches) == (19, 0)
    # Zero errors in n pairs: 1 - 0.05 ** (1 / n).
    assert record.upper_bound == pytest.approx(1 - 0.05 ** (1 / 59))
    assert (record.space_id, record.origin, record.data_id) == (SPACE.id, "calibrated", "set-1")


def test_more_pairs_allow_some_false_matches() -> None:
    record = calibrate(pairs([0.95] * 20, [i / 1000 for i in range(200)]))
    # The published one-sided 95% limit for 4 in 200 is 4.52%, and for 5 in 200 it is 5.18%.
    assert record.false_matches == 4
    assert record.upper_bound == pytest.approx(0.0452, abs=1e-4)
    assert record.value > 0.195


@pytest.mark.parametrize(
    "found",
    [
        [],
        pairs([0.9] * 20, [0.1] * 58),
        pairs([0.9] * 19, [0.1] * 59),
        pairs([0.1] * 20, [0.9] * 59),
    ],
)
def test_too_few_or_useless_pairs_give_no_threshold(found: list[e.Pair]) -> None:
    with pytest.raises(e.CalibrationRefused):
        calibrate(found)


def test_pairs_of_another_space_or_without_a_cosine_are_refused() -> None:
    enough = pairs([0.9] * 20, [0.1] * 59)
    with pytest.raises(e.SpaceMismatch):
        calibrate([*enough, *pairs([0.9], [], OTHERS[2])])
    for score in (math.nan, 1.1, True):
        with pytest.raises(ValueError, match="cosine"):
            calibrate([*enough, *pairs([score], [])])


def test_without_a_calibration_nothing_matches() -> None:
    a = e.Vector(SPACE, (1.0, 0.0))
    record = calibrate(pairs([0.9] * 20, [0.1] * 59))
    assert e.is_match(a, a, "same_claim", [record])
    assert not e.is_match(a, a, "same_claim", [])
    assert not e.is_match(a, a, "link", [record])
    assert not e.is_match(a, a, "same_claim", [replace(record, space_id=OTHERS[0].id)])
    assert not e.is_match(a, e.Vector(SPACE, (0.0, 1.0)), "same_claim", [record])


def test_a_new_calibration_replaces_the_old_one_and_leaves_the_vectors_usable() -> None:
    old = calibrate(pairs([0.9] * 20, [0.1] * 59))
    new = replace(old, value=0.99, day=date(2027, 1, 1))
    assert e.calibration_for([new, old], SPACE, "same_claim") is new


def test_the_numbers_of_today_belong_to_the_measured_space_only() -> None:
    from mitro.memory import gate, links

    values = {r.purpose: r.value for r in sarvam.MEASURED}
    # `recall.MIN_SIMILARITY` is changed for all tests in conftest.py.
    assert values == {"same_claim": gate.SAME_CLAIM, "min_similarity": 0.63, "link": links.NEAR}
    assert {r.purpose: r.origin for r in sarvam.MEASURED}["link"] == "chosen"
    assert e.calibration_for(sarvam.MEASURED, sarvam.MEASURED_SPACE, "link")
    newer = replace(sarvam.MEASURED_SPACE, version="v2")
    assert e.calibration_for(sarvam.MEASURED, newer, "link") is None


def test_sarvam_does_not_retry_an_empty_balance() -> None:
    """The same rule as for its chat, although the status is that of a rate limit."""
    answer = httpx.Response(429, json={"error": {"code": "insufficient_quota_error"}})
    result, requests, _ = run(KINDS["sarvam"], answer, ["a"])
    assert code_of(result) == "rejected" and len(requests) == 1
