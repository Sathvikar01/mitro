"""The parts together: the core names no provider, and a provider that fails changes no memory."""

import ast
import asyncio
import json
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

import httpx
import pytest
from chat_fakes import WIRES, Server, Wire
from pydantic import BaseModel, SecretStr

import mitro
from mitro.domains import contract, reading, work
from mitro.providers import base, chat, embedding, sarvam, sarvam_embedding, voyage_embedding
from mitro.providers.base import Calls, Limits, ProviderError

ROOT = Path(mitro.__file__).parent
NEUTRAL = (base, chat, embedding, contract)
NAMES = re.compile(r"sarvam|anthropic|claude|voyage|openai|gemma|gemini", re.I)
START = datetime(2026, 1, 1, tzinfo=UTC)
USER, NEW_EVENT = UUID(int=1), UUID(int=2)
SCOPE = contract.Scope(USER)


def imports(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found |= {node.module, *(f"{node.module}.{alias.name}" for alias in node.names)}
    return found


@pytest.mark.parametrize("module", NEUTRAL, ids=lambda m: m.__name__)
def test_a_neutral_module_names_no_provider(module: Any) -> None:
    path = Path(module.__file__)
    assert not NAMES.search(path.read_text(encoding="utf-8"))
    assert not any(NAMES.search(name) for name in imports(path))


def test_the_safety_checks_need_no_model() -> None:
    """The contract and both domains work without the package of the providers."""
    for module in (contract, reading, work):
        assert not any(
            name.startswith("mitro.providers") for name in imports(Path(module.__file__))
        )
    assert imports(Path(contract.__file__)) <= {
        "__future__", "__future__.annotations", "collections.abc", "collections.abc.Callable",
        "collections.abc.Iterable", "collections.abc.Mapping", "dataclasses",
        "dataclasses.dataclass", "dataclasses.field",
        "datetime", "datetime.datetime", "typing", "typing.Literal",
        "uuid", "uuid.UUID",
    }  # fmt: skip


def test_production_uses_no_new_package() -> None:
    for path in ROOT.rglob("*.py"):
        if path.parent.name not in ("providers", "domains"):
            new = {n for n in imports(path) if re.match(r"mitro\.(providers|domains)\b", n)}
            assert not new, path


# A provider that fails ------------------------------------------------------------------------


class Answer(BaseModel):
    closes: Literal["yes", "no"]


async def verdict(model: chat.ChatModel, output: type[Answer] | None) -> contract.Verdict:
    """How a caller has to read a reply: only a whole and clear one is an opinion."""
    try:
        reply = await model.chat(
            [{"role": "user", "content": "?"}], Calls(), max_tokens=50, output=output
        )
    except ProviderError:
        return "unknown"
    if reply.finish != "complete":
        return "unknown"
    if output is not None:
        return reply.data.closes if reply.data else "unknown"
    return "yes" if reply.text == "yes" else "no" if reply.text == "no" else "unknown"


def refusal(closes: contract.Verdict) -> str | None:
    """New words of the user against a memory that they once corrected."""
    words = "I do not trust the plan any more."
    moment = START + timedelta(days=2)
    event = contract.Evidence(NEW_EVENT, SCOPE, moment, moment, "user", "note", words)
    target = contract.Memory(SCOPE, "opinion", START, True, START)
    change = contract.Change(
        SCOPE,
        "opinion",
        words,
        (contract.Span(NEW_EVENT, 0, len(words), words),),
        fair="yes",
        target=target,
        closes=closes,
    )
    policy = work.policy(frozenset(), {}, moment)
    return contract.check(change, {NEW_EVENT: event}, policy)


async def slow(request: httpx.Request) -> httpx.Response:
    await asyncio.sleep(5)
    raise AssertionError("the limit did not stop the call")


FAILURES: dict[str, Any] = {
    "timeout": slow,
    "network": httpx.ConnectError("no route"),
    "auth": httpx.Response(401),
    "quota": httpx.Response(429),
    "down": httpx.Response(503),
    "refused request": httpx.Response(400),
    "no json": httpx.Response(200, content=b"<html>"),
    "wrong shape": {"answer": "yes"},
}


@pytest.fixture(params=WIRES, ids=lambda wire: wire.name)
def wire(request: pytest.FixtureRequest) -> Wire:
    return request.param


def ask(wire: Wire, answer: Any, structured: bool = False) -> contract.Verdict:
    model = wire.model(Server([answer] * 2), limits=Limits(seconds=0.05, max_delay=0))
    return asyncio.run(verdict(model, Answer if structured else None))


def test_a_clear_yes_is_the_only_reply_that_closes(wire: Wire) -> None:
    assert refusal(ask(wire, wire.reply("yes"))) is None
    assert refusal(ask(wire, wire.reply("no"))) == "not_closing"


@pytest.mark.parametrize("failure", FAILURES)
def test_a_failed_model_changes_no_memory(wire: Wire, failure: str) -> None:
    assert refusal(ask(wire, FAILURES[failure])) == "not_closing"


def test_a_cut_or_refused_yes_changes_no_memory(wire: Wire) -> None:
    for word, finish in [*wire.finishes.items(), (None, "other")]:
        expected = None if finish == "complete" else "not_closing"
        answer = wire.raw("yes", word, wire.usage(100, 20, 7))
        assert refusal(ask(wire, answer)) == expected, word


def test_a_model_without_structured_output_changes_no_memory() -> None:
    (plain,) = (wire for wire in WIRES if not wire.structured)
    assert refusal(ask(plain, plain.reply("yes"), structured=True)) == "not_closing"


# Vectors --------------------------------------------------------------------------------------

EMBEDDERS: dict[str, tuple[Callable[..., Any], Callable[..., Any], embedding.Space]] = {
    "sarvam": (
        sarvam_embedding.SarvamEmbedder,
        sarvam.client,
        sarvam_embedding.sarvam_space("same-name", "v1", 2),
    ),
    "voyage": (
        voyage_embedding.VoyageEmbedder,
        voyage_embedding.client,
        voyage_embedding.voyage_space("same-name", "v1", 2),
    ),
}


def embed(name: str, answer: Any) -> embedding.Vector | ProviderError:
    build, client, space = EMBEDDERS[name]

    async def go() -> embedding.Vector | ProviderError:
        async with client(
            "https://p.test", SecretStr("k"), httpx.MockTransport(Server([answer] * 2))
        ) as http:
            embedder = build(http, space, limits=Limits(seconds=0.05, max_delay=0))
            try:
                (vector,) = await embedder.embed(["text"], "document", Calls())
                return vector
            except ProviderError as error:
                return error

    return asyncio.run(go())


@pytest.mark.parametrize("name", EMBEDDERS)
@pytest.mark.parametrize("failure", FAILURES)
def test_a_failed_embedder_gives_no_vector(name: str, failure: str) -> None:
    assert isinstance(embed(name, FAILURES[failure]), ProviderError)


def test_equal_numbers_of_two_providers_are_never_compared() -> None:
    answer = json.loads('{"data": [{"index": 0, "embedding": [1, 0]}], "model": "same-name"}')
    one, two = embed("sarvam", answer), embed("voyage", answer)
    assert isinstance(one, embedding.Vector) and isinstance(two, embedding.Vector)
    assert one.values == two.values
    with pytest.raises(embedding.SpaceMismatch):
        embedding.is_match(one, two, "same_claim", sarvam_embedding.MEASURED)


def test_similar_words_alone_never_close_a_memory() -> None:
    """A match of vectors is not a verdict: there is no way to give one to the check."""
    fields = set(contract.Change.__dataclass_fields__)
    assert not fields & {"score", "similarity", "vector", "embedding"}
    assert refusal("unknown") == "not_closing"
