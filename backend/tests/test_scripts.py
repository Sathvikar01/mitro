"""The scripts that count or store something. No script here calls a paid service."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from conftest import STORY, FakeSarvam
from pydantic import SecretStr

from mitro.ai.sarvam import SarvamClient
from mitro.config import Settings
from scripts import companion_eval, memory_eval, memory_lab, seed_shared_books


def answer(status: str = "answered", **more: Any) -> dict[str, Any]:
    empty = {"status": status, "answer": "", "notes": [], "used": [], "shown": [], "attempts": 1}
    return empty | more


def test_a_failed_answer_is_not_a_clean_answer() -> None:
    failed = answer("failed", attempts=0)
    result = {
        "id": "a",
        "memories": [],
        "with_memory": [failed, failed, answer(notes=["You said"], seconds=4.0, inr=0.2)],
        "without_memory": [failed],
        "consolidation_seconds": [1.0],
        "consolidation_calls": [],
        "consolidations_repeated": 0,
        "rejected": [],
        "problems": [],
    }
    follow_up = {"use": "must_not", "evidence": []}
    notes = {"a": {"expected": [], "acceptable": [], "follow_up": follow_up}}
    found = memory_eval.score([result], notes)
    assert found["unwanted_memory"] == {"answers": 1, "shown": 0, "mentioned": 1}
    assert found["follow_up_mentions_memory"]["must_not"] == "1/1"
    assert found["answers"]["with_memory"]["median_seconds"] == 4.0
    assert found["answers"]["with_memory"]["median_inr"] == 0.2
    assert found["answers"]["with_memory"]["statuses"] == {"failed": 2, "answered": 1}
    assert found["answers"]["without_memory"]["median_seconds"] == 0


def test_the_lab_scores_one_answer_and_one_consolidation() -> None:
    ask = {"id": "q", "language": "en"}
    result = {
        "id": "a",
        "book": "alice",
        "memories": [],
        "asks": [ask | {"with_memory": [answer(noted=[], seconds=2.0)]}],
        "consolidation_seconds": [3.0],
        "rejected": [],
    }
    label = {"id": "q", "use": "may", "relevant": [], "tolerated": []}
    notes = {"a": {"expected": [], "acceptable": [], "asks": [label]}}
    found = memory_lab.score([result], notes)
    assert found["seconds"] == {"p50": 2.0, "p95": 2.0}
    assert found["consolidation_seconds"] == [3.0, 3.0]


def test_an_unknown_set_never_runs_the_frozen_cases() -> None:
    with pytest.raises(SystemExit):
        companion_eval.load("dve")
    assert companion_eval.load("dev")["briefings"]


def test_a_second_seed_repairs_the_vectors_and_pays_once(
    database_url: str, sarvam: FakeSarvam, sql: Callable[..., list[dict[str, Any]]]
) -> None:
    # The `shared_book` of another test can still be in this database. A book is known by its text,
    # so this one has another ending.
    text = STORY.replace("Lamp of Hampi", "Lamp of Seeds") + "\n\nThe seeds stayed dry.\n"

    def seed() -> str:
        async def run() -> str:
            http = httpx.AsyncClient(
                transport=httpx.MockTransport(sarvam), base_url="https://api.sarvam.ai"
            )
            client = SarvamClient(Settings(_env_file=None, sarvam_api_key=SecretStr("test")), http)
            try:
                return await seed_shared_books.seed(
                    database_url, client, text.encode(), "seeded.txt", "Public domain."
                )
            finally:
                await client.close()

        factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
        return asyncio.run(run(), loop_factory=factory)

    try:
        sarvam.fail = {"/v2/embeddings": httpx.Response(400, json={})}
        first = seed()
        assert "added" in first and "vectors incomplete" in first
        sarvam.fail = {}
        second = seed()
        assert "already there" in second and "vectors complete" in second
        missing = (
            "select 1 from passages p join books b on b.id = p.book_id"
            " where b.title = 'The Lamp of Seeds' and p.kind in ('text', 'verse')"
            " and p.embedding is null"
        )
        assert sql(missing) == []
        paid = len(sarvam.calls("/v2/embeddings"))
        assert "vectors complete" in seed()
        assert len(sarvam.calls("/v2/embeddings")) == paid

        # A copy from an importer that lost the lines of a verse. The next seed mends its text.
        mine = "book_id = (select id from books where title = 'The Lamp of Seeds')"
        before = sql(f"select id, content, kind from passages where {mine} order by seq")
        sql(
            "update passages set content = 'flat', kind = 'text', text_hash = repeat('0', 64)"
            f" where {mine} and seq = 2"
        )
        assert "already there" in seed()
        assert sql(f"select id, content, kind from passages where {mine} order by seq") == before
        assert len(sarvam.calls("/v2/embeddings")) == paid
    finally:
        sql("delete from books where owner_id is null and rights_note = 'Public domain.'")
