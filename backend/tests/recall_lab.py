"""Run explicitly with pytest. See evals/recall/README.md for the frozen contract."""

import asyncio
import hashlib
import importlib.util
import json
import os
import struct
import subprocess
import sys
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace
from uuid import UUID, uuid4

import psycopg
import pytest

from mitro.ai.retrieval import SearchQuery
from mitro.ai.sarvam import CallLog
from mitro.db import Database
from mitro.memory import own_words, recall, when

BASE = "5b7075d6c338dbd41ab939c13a5831a469cd444b"
SHA = "8ec2717c4a100e329f19e90cabea103ac4805b17c6892469d081e59f175bbeb2"
ROOT = Path(os.environ["RECALL_LAB"])
SPLITS = {"dev": ["0", "1"], "final": list("23456789"), "books": ["alice", "jungle"]}
SPLITS["transfer"] = [f"lm{i}" for i in range(25)]
SPLITS["evolution"] = ["change-alice", "change-jungle"]
NO_INDEX = os.getenv("RECALL_NO_INDEX") == "1"


def baseline(tmp_path, name="own_words", digest=SHA):
    source = subprocess.check_output(  # noqa: S603
        ["git", "show", f"{BASE}:backend/mitro/memory/{name}.py"]  # noqa: S607
    )
    if hashlib.sha256(source).hexdigest() != digest:
        raise ValueError("Wrong baseline")
    path = tmp_path / f"original_{name}.py"
    path.write_bytes(source)
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module
    spec.loader.exec_module(module)
    return module


class Replay:
    settings = SimpleNamespace(memory_source_index_enabled=not NO_INDEX)

    def __init__(self, docs):
        self.docs = docs
        self.inputs = 0

    async def embed(self, texts, log):
        self.inputs += len(texts)
        return [self.docs[t] for t in texts]


def seed(url, reader, book, diary, vectors, complete):
    ids = {key: uuid4() for key in diary}
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        cur.executemany(
            "insert into reader_events (event_id, reader_id, book_id, author, event_type,"
            " payload, idempotency_key, created_at) values (%s,%s,%s,'reader',"
            " 'REFLECTION_RECORDED',%s::jsonb,%s,now()-make_interval(secs => %s))",
            [
                (ids[k], reader, book, json.dumps({"text": t}), ids[k].hex, len(ids) - i)
                for i, (k, t) in enumerate(diary.items())
            ],
        )
        cur.executemany(
            "insert into memory_checkpoints (event_id,reader_id,memory_ids,source_embedding)"
            " values (%s,%s,'{}',%s::extensions.vector)",
            [
                (event, reader, None if NO_INDEX else recall.as_vector(v))
                for event, v in zip(ids.values(), vectors, strict=True)
            ],
        )
        if complete:
            cur.execute(
                "insert into memories (reader_id,book_id,kind,text,event_ids,embedding)"
                " select e.reader_id,e.book_id,'episodic',left(e.payload->>'text',600),"
                " array[e.event_id],c.source_embedding from reader_events e"
                " join memory_checkpoints c using(event_id) where e.reader_id=%s",
                (reader,),
            )
        cur.execute("analyze reader_events")
        cur.execute("analyze memories")
        cur.execute("analyze memory_checkpoints")
        cur.execute("analyze passages")
        cur.execute("analyze chapters")
    return {v: k for k, v in ids.items()}


async def compare(url, reader, book, keys, docs, questions, vectors, old, old_when):
    db = Database(url)
    out = []
    async with db.pool, db.reader_tx(reader) as conn:
        for i, (question, vec) in enumerate(zip(questions, vectors, strict=True)):
            query = SearchQuery(question, None) if vec is None else SearchQuery(question, vec, vec)
            pair = {}
            variants = [("old", old), ("new", own_words)]
            for name, mod in variants[:: (-1 if i % 2 else 1)]:
                clock = old_when if name == "old" else when
                window = clock.When(first=clock.asks_first(question))
                replay = Replay(docs)
                start = perf_counter()
                options = {"source_index": not NO_INDEX} if name == "new" else {}
                rows = await mod.saved(
                    conn, reader, book, query, None, question, when=window, **options
                )
                result = await mod.closest(
                    replay, CallLog(), rows, query, set(), question if window.first else ""
                )
                elapsed = (perf_counter() - start) * 1000
                assert len(result) <= 8
                assert all(row["book_id"] == book and row["event_id"] in keys for row in rows)
                pair[name] = {
                    "ids": [keys[row["event_id"]] for row in result],
                    "inputs": replay.inputs,
                    "ms": round(elapsed, 3),
                }
            out.append(pair)
    return out


@pytest.mark.parametrize("name", SPLITS[os.environ.get("RECALL_SPLIT", "dev")])
@pytest.mark.parametrize(
    "complete", [False] if os.getenv("RECALL_SPLIT") == "transfer" else [False, True]
)
def test_recall(tmp_path, database_url, reader, book, name, complete):
    root = ROOT / f"mitro-recall-{name}"
    case = json.loads(root.with_suffix(".json").read_text(encoding="utf8"))
    raw = root.with_suffix(".bin").read_bytes()
    vectors = [list(v) + [0.0] * 384 for v in struct.iter_unpack("<384f", raw)]
    diary = case["diary"]
    n = len(diary)
    docs = {
        "title: none | text: " + t[:400] + " ": v
        for t, v in zip(diary.values(), vectors[:n], strict=True)
    }
    keys = seed(database_url, reader.id, UUID(book), diary, vectors[:n], complete)
    questions = [q for q, _ in case["probes"]]
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    pairs = asyncio.run(
        compare(
            database_url,
            reader.id,
            UUID(book),
            keys,
            docs,
            questions,
            [None] * len(questions) if os.getenv("RECALL_OFFLINE") == "1" else vectors[n:],
            baseline(tmp_path),
            baseline(
                tmp_path, "when", "8f8aa4d9ffec668ca94ddcb3798be318f7fe5fdc3a68dfb4eac4a110c7756510"
            ),
        ),
        loop_factory=factory,
    )
    for pair, (_, gold) in zip(pairs, case["probes"], strict=True):
        pair["gold"] = list(map(str, gold))
    if "types" in case:
        for pair, kind in zip(pairs, case["types"], strict=True):
            pair["type"] = kind
    indexed = not NO_INDEX and os.getenv("RECALL_OFFLINE") != "1"
    record = {"n": n, "total": case["total"], "pairs": pairs, "index_inputs": n if indexed else 0}
    dest = ROOT / f"{os.environ.get('RECALL_RUN', 'run')}-{name}-{int(complete)}.json"
    dest.write_text(json.dumps(record), encoding="utf8")
    print(
        dest.name,
        [
            sum(bool(p["gold"]) and set(p["gold"]) <= set(p[k]["ids"]) for p in pairs)
            for k in ("old", "new")
        ],
        len(pairs),
        flush=True,
    )
