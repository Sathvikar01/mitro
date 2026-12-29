"""What dreaming does to memories, operation by operation. See docs/memory-phase-1/measurement.md.

    python -m scripts.memory_ops run --out OUT.json [--orders N] [--confused] [--relation-check]
    python -m scripts.memory_ops run --out OUT.json --live --max-inr 5   # A real model. It costs.
    python -m scripts.memory_ops show RESULT.json [MORE.json] [--expect scripted|live]
    python -m scripts.memory_ops relations                # Checks the relation set. No model.
    python -m scripts.memory_ops relations --out OUT.json --live --max-inr 5
    python -m scripts.memory_ops closings-sql             # Prints a read-only query. Runs nothing.

`run` needs TEST_DATABASE_URL, a PostgreSQL server on this computer. It makes a database of its own
there and drops it at the end. Without --live no network is used and nothing is paid.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
import uuid
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import psycopg
from fastapi.testclient import TestClient
from psycopg.rows import dict_row
from pydantic import SecretStr

from mitro.ai.prompts import RELATION_PROMPT
from mitro.ai.sarvam import HOLD_MEMORY, CallLog, SarvamClient, SarvamError
from mitro.ai.verdicts import ask
from mitro.config import Settings
from mitro.main import create_app
from mitro.memory import meaning

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend/tests"))  # The readers and the fake service live there.

import conftest  # noqa: E402
import integrity_lab as lab  # noqa: E402

RELATIONS = ROOT / "backend/evals/memory/relations"
VERDICTS = ("REPLACES", "REFINES", "REPEATS", "UNRELATED", "UNCLEAR")
CLOSES = {"REPLACES", "REFINES"}  # The older note is not in use after these.
FIELDS = "id domain language note kind by_reader words verdict effect case".split()
PAIRS_IN_ONE_CALL = 8

# Counts only: no id and no words of a reader leave the database. A row can be in more than one
# line. A line above 0 is a reason to look, not a proof: true changes can look like this too.
CLOSINGS_SQL = """\
-- Suspicious closings of memories in the past. Read only. Run it as the owner of the database.
begin transaction read only;
with said as (
  select m.*, (select max(e.created_at) from public.reader_events e
      where e.event_id = any (m.event_ids) or exists (select 1 from public.memory_support s
        where s.memory_id = m.id and s.event_id = e.event_id)) as said_at,
    exists (select 1 from public.reader_events e where e.event_id = any (m.event_ids)
      and e.event_type = 'MEMORY_CORRECTED') as corrected,
    -- Words of four letters or more. Other scripts have shorter words, so one letter is enough.
    array(select distinct w[1] from regexp_matches(lower(m.text),
      '[a-z]{4,}|[^\\x01-\\x7f]+', 'g') w
      where w[1] <> all ('{sees,finds,thinks,feels,believes,asked,asks,wonders,wants,likes,reader,
        that,this,with,from,about,more,than,also,still,longer}'::text[])) as words
  from public.memories m
), pair as (
  select o.kind as old_kind, n.kind as new_kind, o.words as old_words, n.words as new_words,
    o.corrected, o.said_at, o.book_id as old_book, n.book_id as new_book,
    (select max(e.created_at) from public.reader_events e
      where e.event_id = any (n.event_ids) and e.event_id <> all (o.event_ids)) as new_said_at,
    -- A new correction, or a wish that the reader widened, is a closing by the reader.
    exists (select 1 from public.reader_events e where e.event_id = any (n.event_ids)
      and e.event_id <> all (o.event_ids) and e.event_type = 'MEMORY_CORRECTED')
      or n.event_ids <@ o.event_ids as by_reader
  from said n join said o on o.id = n.supersedes_id and o.reader_id = n.reader_id
), run as (select * from pair where not by_reader)
select '0 replaced by a run, all' as closing, count(*) from run
union all select '1 a wish replaced another kind',
  count(*) from run where new_kind = 'preference' and old_kind <> 'preference'
union all select '2 another kind replaced a wish',
  count(*) from run where old_kind = 'preference' and new_kind <> 'preference'
union all select '3 the two texts share no word',
  count(*) from run where not old_words && new_words
union all select '4 the same, and the reader had corrected the old one',
  count(*) from run where not old_words && new_words and corrected
union all select '5 older words replaced newer ones',
  count(*) from run where new_said_at <= said_at
union all select '6 a memory for every book became one of one book',
  count(*) from run where old_book is null and new_book is not null and old_kind <> 'preference'
union all select '7 a run took a wish back',
  count(*) from public.memory_proposals p join public.memories m on m.id = p.memory_id
  where p.action = 'retract' and p.outcome = 'accepted' and m.kind = 'preference'
union all select '8 closed, and nothing stands in its place',
  count(*) from said o where o.status = 'superseded'
    and not exists (select 1 from public.memories n where n.supersedes_id = o.id)
order by 1;
rollback;
"""


# A world of its own ----------------------------------------------------------------------------


@contextmanager
def own_database() -> Iterator[str]:
    server = os.environ.get("TEST_DATABASE_URL")
    if not server:
        sys.exit("Set TEST_DATABASE_URL to a PostgreSQL server on this computer.")
    host = psycopg.conninfo.conninfo_to_dict(server).get("host")
    if host not in ("127.0.0.1", "localhost", "::1"):
        sys.exit("This makes and drops a database, so it runs only on a server of this computer.")
    name = f"ops_{uuid.uuid4().hex[:10]}"
    url = psycopg.conninfo.make_conninfo(server, dbname=name)
    scripts = [ROOT / "backend/tests/supabase_shim.sql"]
    scripts += sorted((ROOT / "supabase/migrations").glob("*.sql"))
    with psycopg.connect(server, autocommit=True) as conn:
        conn.execute(f'create database "{name}"')
        try:
            conn.execute("select pg_advisory_lock(1)")  # Roles belong to the whole server.
            with psycopg.connect(url, autocommit=True) as own:
                for script in scripts:
                    own.execute(script.read_text(encoding="utf-8"))
            conn.execute("select pg_advisory_unlock(1)")
            yield url
        finally:
            conn.execute(f'drop database "{name}" with (force)')


@contextmanager
def world(url: str, settings: Settings, fake: Any | None) -> Iterator[tuple[Any, Any, str]]:
    """The real app on this database: a maker of readers, a way to run SQL, and a book.

    `fake` answers in the place of the service. None: the real one is called."""
    app = create_app(settings)
    with (
        TestClient(app) as client,
        psycopg.connect(url, autocommit=True, row_factory=dict_row) as conn,
    ):
        if fake is not None:
            transport = httpx.MockTransport(fake)
            http = httpx.AsyncClient(transport=transport, base_url="https://api.sarvam.ai")
            app.state.sarvam = SarvamClient(settings, http)
        key = SimpleNamespace(key=conftest.KEY.public_key())
        app.state.verifier.keys = SimpleNamespace(get_signing_key_from_jwt=lambda _: key)

        def sql(query: str, *params: Any) -> list[dict[str, Any]]:
            cursor = conn.execute(query, params)
            return cursor.fetchall() if cursor.description else []

        def reader() -> conftest.Reader:
            person = uuid.uuid4()
            sql("insert into auth.users (id, email) values (%s, %s)", person, f"{person}@test")
            sql("update profiles set is_synthetic = true where id = %s", person)
            return conftest.Reader(client, person)

        # One book for all readers, like a demonstration book.
        book = reader().import_story()
        sql("update books set owner_id = null where id = %s", book)
        yield reader, sql, book


def settings_for(url: str, *, live: bool, max_inr: float, relation_check: bool) -> Settings:
    """Live runs take the key from the environment. Nothing else of it is used."""
    key = Settings().sarvam_api_key if live else SecretStr("scripted")
    if live and not key.get_secret_value():
        sys.exit("A live run needs SARVAM_API_KEY.")
    return Settings(
        _env_file=None,
        database_url=SecretStr(url),
        supabase_url=conftest.SUPABASE,
        sarvam_api_key=key,
        memory_relation_check_enabled=relation_check,
        # The database refuses a dream when what is paid and held would pass this limit.
        daily_spend_limit_inr=max_inr if live else 1_000_000,
        daily_call_limit=100_000,
        minute_call_limit=100_000,
    )


# The commands ----------------------------------------------------------------------------------


def run(args: argparse.Namespace) -> lab.Report:
    live, chosen = args.live, lab.histories(args.orders)
    with own_database() as url:
        settings = settings_for(
            url, live=live, max_inr=args.max_inr or 0, relation_check=args.relation_check
        )
        fake = None if live else conftest.FakeSarvam()
        with world(url, settings, fake) as (reader, sql, book):
            if fake is not None:
                return lab.run_scripted(
                    reader, fake, sql, book, chosen, settings, confused=args.confused
                )
            return run_live(reader, sql, book, chosen, settings, args.max_inr, args.pace)


def run_live(
    reader_for: Callable[[], Any],
    sql: Any,
    book: str,
    chosen: Sequence[lab.History],
    settings: Settings,
    max_inr: float,
    pace: float = 0,
) -> lab.Report:
    """The same histories with the real service. It stops before the limit, and says so.

    `pace` is the least time in seconds between two dreams. The service allows about 60 calls a
    minute, and a dream makes two or three."""
    started = 0.0

    def wait() -> None:
        nonlocal started
        time.sleep(max(0.0, started + pace - time.monotonic()))
        started = time.monotonic()

    report = lab.Report("live", lab.manifest("live", settings, [asdict(h) for h in chosen]))

    def spent() -> float:
        return float(sql("select coalesce(sum(cost_inr), 0) as inr from model_calls")[0]["inr"])

    for history in chosen:
        if spent() + HOLD_MEMORY * len(history.steps) > max_inr:
            report.stopped = f"max_inr {max_inr}"
            break
        reader = reader_for()
        try:
            played = lab.play(reader, history, book, wait)
        except Exception as error:
            failure = {"history": history.id, "error": f"{type(error).__name__}: {error}"[:300]}
            report.failures.append(failure)
            continue
        failed = sql(
            "select error_code from memory_runs where reader_id = %s and status = 'failed'",
            reader.id,
        )
        if "limited" in played["outcomes"]:
            report.stopped = f"max_inr {max_inr}"
            break
        if failed:  # The service, not the memory. It is not a score of zero, and it is not hidden.
            codes = ", ".join(str(row["error_code"]) for row in failed)
            report.failures.append({"history": history.id, "error": codes})
        report.rows.append(lab.score(sql, reader.id, history, played))
    report.cost_inr = round(spent(), 6)
    return report


def load_relations() -> list[dict[str, Any]]:
    rows = []
    for path in sorted(RELATIONS.glob("*.jsonl")):
        rows += [json.loads(line) for line in path.read_text("utf-8").splitlines() if line]
    return rows


def check_relations(rows: Sequence[dict[str, Any]]) -> list[str]:
    """What is wrong with the set. An empty list: it can be used."""
    problems = []
    seen: set[tuple[str, str]] = set()
    for row in rows:
        name = row.get("id", "?")
        if sorted(row) != sorted(FIELDS):
            problems.append(f"{name}: other fields")
            continue
        if row["verdict"] not in VERDICTS[:4]:
            problems.append(f"{name}: verdict {row['verdict']}")
        if row["effect"] not in EFFECTS[row["verdict"]]:
            problems.append(f"{name}: effect {row['effect']} for {row['verdict']}")
        if (pair := (row["note"], row["words"])) in seen:
            problems.append(f"{name}: the same pair two times")
        seen.add(pair)
    ids = Counter(row.get("id") for row in rows)
    return problems + [f"{i}: the same id two times" for i, n in ids.items() if n > 1]


EFFECTS = {
    "REPLACES": ("replace", "close"),  # `close`: the words only take the note back.
    "REFINES": ("new_version",),
    "REPEATS": ("add_source",),
    "UNRELATED": ("keep_both", "refuse_retraction"),
}


CALL_FACTS = ("status", "error_code", "attempt", "latency_ms", "input_tokens", "output_tokens")


def relation_scores(
    rows: Sequence[dict[str, Any]], answers: Sequence[str | None]
) -> dict[str, Any]:
    """`answers`: the verdict of each row. None or UNCLEAR closes nothing (R7)."""
    pairs = list(zip(rows, answers, strict=True))

    def share(chosen: list[Any], bad: Callable[[Any], bool]) -> dict[str, Any]:
        n = sum(map(bad, chosen))
        return {"n": n, "of": len(chosen), "rate": round(n / len(chosen), 4) if chosen else None}

    unrelated = [p for p in pairs if p[0]["verdict"] == "UNRELATED"]
    changes = [p for p in pairs if p[0]["verdict"] == "REPLACES"]
    return {
        "false_closings": share(unrelated, lambda p: p[1] in CLOSES),
        "lost_changes": share(changes, lambda p: p[1] not in CLOSES),
        "exact": share(pairs, lambda p: p[1] == p[0]["verdict"]),
        "unclear": share(pairs, lambda p: p[1] in (None, "UNCLEAR")),
        "confusion": dict(Counter(f"{row['verdict']} -> {answer}" for row, answer in pairs)),
    }


async def ask_relations(rows: Sequence[dict[str, Any]], max_inr: float) -> dict[str, Any]:
    """The prompt alone, on the open set. A batch that fails counts as failed, not as an answer."""
    settings = settings_for("", live=True, max_inr=max_inr, relation_check=True)
    sarvam, log = SarvamClient(settings), CallLog()
    asked: list[dict[str, Any]] = []
    answers: list[str | None] = []
    failures, stopped = [], None
    try:
        for start in range(0, len(rows), PAIRS_IN_ONE_CALL):
            if log.cost_inr + HOLD_MEMORY > max_inr:
                stopped = f"max_inr {max_inr}"
                break
            part = rows[start : start + PAIRS_IN_ONE_CALL]
            items = "\n\n".join(
                # As a run shows a pair to the model.
                meaning._pair(
                    n, meaning.Pair(row["note"], [(row["words"], "")], own=row["by_reader"])
                )
                for n, row in enumerate(part, start=1)
            )
            try:
                answers += await ask(
                    sarvam, log, prompt=RELATION_PROMPT, items=items, letter="D",
                    count=len(part), words=VERDICTS, max_tokens=1200,
                )  # fmt: skip
                asked += part
            except SarvamError as error:
                failures.append({"history": part[0]["id"], "error": str(error)})
    finally:
        await sarvam.close()
    return {
        "mode": "live",
        "manifest": lab.manifest("live", settings, list(rows)),
        "rows": [
            {"id": row["id"], "expected": row["verdict"], "answer": answer}
            for row, answer in zip(asked, answers, strict=True)
        ],
        "failures": failures,
        "cost_inr": round(log.cost_inr, 6),
        "calls": [{k: r.get(k) for k in CALL_FACTS} for r in log.rows],
        "stopped": stopped,
        "metrics": relation_scores(asked, answers),
    }


def relations(args: argparse.Namespace) -> None:
    rows = load_relations()
    problems = check_relations(rows)
    print(f"{len(rows)} pairs", dict(Counter(row["verdict"] for row in rows)))
    for name in ("domain", "language", "case"):
        print(f"{name}:", dict(Counter(row[name] for row in rows)))
    if problems:
        sys.exit("\n".join(problems))
    if args.live:
        result = asyncio.run(ask_relations(rows, args.max_inr))
        save(args.out, result)
        print("mode: live", json.dumps(result["metrics"], indent=1))


def save(path: Path, result: dict[str, Any]) -> None:
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", "utf-8")


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    commands = top.add_subparsers(dest="command", required=True)
    play = commands.add_parser("run")
    play.add_argument("--orders", type=int, default=1, help="orders of reading for each history")
    play.add_argument("--confused", action="store_true", help="a script that updates wrong targets")
    play.add_argument("--relation-check", action="store_true")
    pairs = commands.add_parser("relations")
    for one in (play, pairs):
        one.add_argument("--out", type=Path)
        one.add_argument("--live", action="store_true", help="call the real service, and pay")
        one.add_argument("--max-inr", type=float, help="a live run stops before this cost")
        one.add_argument("--pace", type=float, default=0, help="seconds between two live dreams")
    show = commands.add_parser("show")
    show.add_argument("results", type=Path, nargs="+")
    show.add_argument("--expect", choices=lab.MODES)
    commands.add_parser("closings-sql")
    return top


def main(argv: Sequence[str] | None = None) -> None:
    top = parser()
    args = top.parse_args(argv)
    if args.command in ("run", "relations"):
        if args.live and not (args.max_inr and args.max_inr > 0):
            top.error("--live needs --max-inr with a limit above 0")
        if args.max_inr is not None and not args.live:
            top.error("--max-inr belongs to --live. Without --live nothing is paid")
        if args.live and getattr(args, "confused", False):
            top.error("--confused is a script. It cannot be --live")
        if args.out is None and (args.live or args.command == "run"):
            top.error("--out is missing. A run without its raw rows proves nothing")
    if args.command == "closings-sql":
        print(CLOSINGS_SQL, end="")
    elif args.command == "relations":
        relations(args)
    elif args.command == "show":
        found = [lab.Report.load(json.loads(path.read_text("utf-8"))) for path in args.results]
        print(lab.render(lab.merge(found), args.expect))
    else:
        report = run(args)
        save(args.out, report.as_dict())
        print(lab.render(report))


if __name__ == "__main__":
    main()
