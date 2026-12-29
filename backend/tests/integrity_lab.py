"""Measure what dreaming does to the memories of a reader, operation by operation.

A history is a list of steps with labels: each statement has a topic and the view that it gives.
From the labels alone follows what must be in use at the end, whatever the order of reading. The
score compares event ids and labels, never sentences, and no model judges. So the same code scores
a scripted model and a real one. The two are never one number: see `merge`.

`scripts/memory_ops.py` runs it from the command line, `test_integrity.py` in the tests.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import subprocess
import uuid
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from conftest import Reader

from mitro.ai import prompts
from mitro.config import Settings

ROOT = Path(__file__).resolve().parents[2]
SEED = 20261229
Mode = Literal["scripted", "live"]
MODES: tuple[Mode, ...] = ("scripted", "live")
Sql = Callable[..., list[dict[str, Any]]]


# What a scripted model writes ------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Claim:
    """What one statement says. `memory` is the sentence that a good model writes for it. None: the
    words take the topic back."""

    topic: str
    memory: str | None
    kind: str = "semantic"


def scripted_model(
    claims: Mapping[str, Claim],
    corrected: Mapping[str, str] | None = None,
    *,
    confused: bool = False,
) -> Callable[[str], str]:
    """A model without mistakes. For each topic of a batch it writes the last view, with the action
    that fits the memories in the prompt. `corrected`: texts of the reader, and their topics.

    `confused`: it makes the known mistake. For a new topic it replaces the first memory that it
    sees. This shows what the code stops, not how often a real model does it."""
    topics = {c.memory: c.topic for c in claims.values() if c.memory} | dict(corrected or {})

    def reply(prompt: str) -> str:
        shown = re.findall(r'<memory id="(M\d+)"[^>]*>(.*?)</memory>', prompt)
        events = re.findall(
            r'<event id="(E\d+)"[^>]*>(.*?)(?:<about>.*?</about>)?</event>', prompt, re.DOTALL
        )
        last: dict[str, list[tuple[str, str]]] = {}
        view: dict[str, Claim] = {}
        for ref, words in events:
            if claim := claims.get(words):
                if view.get(claim.topic) != claim:
                    last[claim.topic] = []
                view[claim.topic] = claim
                last[claim.topic].append((ref, words))
        blocks = []
        for topic, claim in view.items():
            about = [m for m in shown if topics.get(m[1]) == topic]
            blocks.append(_block(claim, last[topic], about or (shown[:1] if confused else [])))
        return "\n".join([*filter(None, blocks), "END"]) if any(blocks) else "NONE"

    return reply


def _block(claim: Claim, said: list[tuple[str, str]], known: list[tuple[str, str]]) -> str:
    same = [ref for ref, text in known if text == claim.memory]
    if claim.memory is None:
        if not known:
            return ""
        action = f"RETRACT {known[0][0]}"
    else:
        action = f"SAME {same[0]}" if same else f"UPDATE {known[0][0]}" if known else "ADD"
    lines = [f"ACTION: {action}"]
    lines += [f"KIND: {claim.kind}"] if claim.memory else []
    lines += [f"QUOTE {ref}: {words}" for ref, words in said]
    lines += [f"MEMORY: {claim.memory}"] if claim.memory else []
    return "\n".join(lines)


# Histories --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Step:
    """`say`: a statement. `end`: the session ends. `read`: a dream. `delete`: the reader deletes
    the statement `key`. `correct`: the reader writes the memory of the topic anew."""

    do: Literal["say", "end", "read", "delete", "correct"]
    key: str = ""
    text: str = ""
    topic: str = ""
    view: str | None = None  # None in a statement: it takes the topic back.
    memory: str | None = None
    where: Literal["free", "session", "private"] = "free"


@dataclass(frozen=True, slots=True)
class History:
    id: str
    steps: tuple[Step, ...]

    @property
    def claims(self) -> dict[str, Claim]:
        return {s.text: Claim(s.topic, s.memory) for s in self.steps if s.do == "say" and s.topic}

    @property
    def final_texts(self) -> list[str]:
        """What a model without mistakes leaves in use: for each topic, the last view in time."""
        last = {s.topic: s.memory for s in self.steps if s.do == "say" and s.topic}
        return sorted(text for text in last.values() if text)

    @property
    def corrected(self) -> dict[str, str]:
        return {s.text: s.topic for s in self.steps if s.do == "correct"}


LAMP = {
    "promise": ("The lamp feels like a promise to me.", "Sees the lamp as a promise."),
    "threat": ("The lamp is a threat to me.", "Sees the lamp as a threat."),
    "debt": ("The lamp looks like a debt to me.", "Sees the lamp as a debt."),
}
PARROT = {
    "wise": ("The parrot seems wise to me.", "Finds the parrot wise."),
    "cruel": ("The parrot sounds cruel to me.", "Finds the parrot cruel."),
}
TOPICS = {"lamp": LAMP, "parrot": PARROT}


def said(key: str, topic: str, view: str, where: Any = "free") -> Step:
    text, memory = TOPICS[topic][view]
    return Step("say", key, text, topic, view, memory, where)


def back(key: str, topic: str, where: Any = "free") -> Step:
    return Step("say", key, f"Forget what I said about the {topic}.", topic, None, None, where)


def sampled_views(number: int) -> list[tuple[str, str]]:
    """The statements of one history in the order of time: 3 to 5 about the lamp, where most of
    them change the view, and up to 2 about the parrot between them."""
    rng = random.Random(f"{SEED}-{number}")
    views: list[tuple[str, str]] = []
    now = ""
    for _ in range(rng.randint(3, 5)):
        others = [v for v in LAMP if v != now]
        now = now if now and rng.random() < 0.2 else rng.choice(others)
        views.append(("lamp", now))
    if len(set(views)) == 1:  # At least one change, so that an order can matter.
        views[-1] = ("lamp", next(v for v in LAMP if v != now))
    for _ in range(rng.randint(0, 2)):
        views.insert(rng.randint(0, len(views)), ("parrot", rng.choice(list(PARROT))))
    return views


def arrival(number: int, order: int) -> History:
    """One way in which these statements can be read. Some belong to a session that ends later. The
    others are read at once. In each order after the first, newer words are read first."""
    views = sampled_views(number)
    rng = random.Random(f"{SEED}-{number}-{order}")
    while True:
        held = {i for i in range(len(views)) if rng.random() < 0.5} or {rng.randrange(len(views))}
        end = rng.randint(max(held), len(views) - 1)
        steps: list[Step] = []
        for i, (topic, view) in enumerate(views):
            where = "session" if i in held else "free"
            steps.append(said(f"s{i}", topic, view, where))
            if where == "free":
                steps.append(Step("read"))
            if i == end:
                steps.append(Step("end"))
        history = History(f"order-{number}-{order}", (*steps, Step("read")))
        if order == 0 or _out_of_order(history):
            return history


def fixed_histories() -> list[History]:
    """One history for each operation: form, repeat, change, return, take back, correct, delete."""
    end, read = Step("end"), Step("read")

    def session(*steps: Step) -> list[Step]:
        return [
            *(Step("say", s.key, s.text, s.topic, s.view, s.memory, "session") for s in steps),
            end,
        ]

    a, b = said("a", "lamp", "promise"), said("b", "lamp", "threat")
    again, wise = said("c", "lamp", "promise"), said("p", "parrot", "wise")
    fillers = [Step("say", f"f{i}", f"Quiet page number {i}.") for i in range(23)]
    grief = Step("correct", "x", "I see the lamp as grief.", "lamp", "grief")
    many = [
        Step("say", f"n{i}", f"The {w} worries me a lot.", w, "worry", f"Finds the {w} worrying.")
        for i, w in enumerate(MANY)
    ]
    plans: dict[str, list[Step]] = {
        "form-two": session(a, wise),
        "repeat": [*session(a), *session(again)],
        "change": [*session(a, wise), *session(b)],
        "return": [*session(a), *session(b), *session(again)],
        "return-late-batch": [*session(a), *session(b, *fillers, again)],
        "take-back": [*session(a, wise), *session(back("r", "lamp"))],
        "correct": [*session(a), grief],
        "correct-then-change": [*session(a), grief, *session(b)],
        "private": [
            *session(a),
            Step("say", "q", LAMP["threat"][0], "lamp", "threat", LAMP["threat"][1], "private"),
            end,
        ],
        "delete-only": [*session(a, wise), Step("delete", "a")],
        "delete-oldest": [*session(a), *session(b), Step("delete", "a"), read],
        "delete-newest": [*session(a), *session(b), Step("delete", "b"), read],
        "many-ideas": [*session(*many), read, read],
    }
    return [History(name, tuple(steps)) for name, steps in plans.items()]


MANY = "apple bread candle desert engine forest garden hammer island jungle kettle ladder".split()


def histories(orders: int = 1) -> list[History]:
    return [*fixed_histories(), *(arrival(n, o) for n in range(30) for o in range(orders))]


# One run ---------------------------------------------------------------------------------------


def write(reader: Reader, step: Step, book: str, session: str | None) -> str:
    statement = {"event_type": "REFLECTION_RECORDED", "text": step.text}
    body = {"statement": statement, "session_id": session, "book_id": book}
    body["idempotency_key"] = uuid.uuid4().hex
    return reader.ok("POST", "/statements", json=body)["event_id"]


def play(
    reader: Reader, history: History, book: str, before_read: Callable[[], None] = lambda: None
) -> dict[str, Any]:
    """Do the steps through the API. Return the event id of each key, and the outcome of each dream.

    `before_read` runs before each step that can start a dream: the scripted model puts its replies
    there. All statements are reflections about one book.
    """
    keys: dict[str, str] = {}
    outcomes: list[str] = []
    session: str | None = None
    private = False
    for step in history.steps:
        if step.do == "say":
            if step.where != "free" and (session is None or private != (step.where == "private")):
                before_read()  # A new session ends the open one, and nothing else reads its words.
                session, private = str(uuid.uuid4()), step.where == "private"
                body = {"session_id": session, "without_memory": private}
                reader.ok("POST", f"/books/{book}/sessions", json=body)
            keys[step.key] = write(reader, step, book, session if step.where != "free" else None)
        elif step.do == "end":
            before_read()
            reader.ok("POST", f"/sessions/{session}/end")
            session = None
        elif step.do == "read":
            before_read()
            outcomes.append(reader.ok("POST", "/memories/consolidation")["outcome"])
        elif step.do == "delete":
            reader.ok("DELETE", f"/events/{keys[step.key]}")
        elif step.do == "correct":
            page = _page_of(reader, history, step.topic, keys)
            if page is None:  # Nothing was formed, so the reader sees nothing to correct.
                continue
            body = {"text": step.text, "idempotency_key": uuid.uuid4().hex}
            made = reader.ok("POST", f"/memories/{page}/correction", json=body)["id"]
            shown = next(m for m in reader.ok("GET", "/memories") if m["id"] == made)
            keys[step.key] = shown["evidence"][-1]["event_id"]
    return {"keys": keys, "outcomes": outcomes}


def _page_of(reader: Reader, history: History, topic: str, keys: dict[str, str]) -> str | None:
    about = {keys[s.key] for s in history.steps if s.topic == topic and s.key in keys}
    for memory in reader.ok("GET", "/memories"):
        if memory["status"] == "active" and about & {e["event_id"] for e in memory["evidence"]}:
            return memory["id"]
    return None


# The score --------------------------------------------------------------------------------------

_MEMORIES = """
select m.id::text, m.status, m.text, m.closed_by,
  array(select unnest(m.event_ids) except select unnest(o.event_ids) from memories o
    where o.id = m.supersedes_id except select s.event_id from memory_support s
    where s.memory_id = m.supersedes_id)::text[] as own,
  m.event_ids::text[] || array(select s.event_id::text from memory_support s
    where s.memory_id = m.id) as sources,
  coalesce(m.closed_event_ids::text[], '{}') as closing
from memories m where m.reader_id = %s
"""
# What stands behind a memory and must not: no such event, of another person, or a private one.
_BAD_EVIDENCE = """
with cited as (
  select m.id, m.reader_id, unnest(m.event_ids) as event_id from memories m where m.reader_id = %s
  union all
  select s.memory_id, s.reader_id, s.event_id from memory_support s where s.reader_id = %s)
select count(*)::int as cited, count(*) filter (where e.event_id is null
  or e.reader_id <> c.reader_id or e.without_memory)::int as bad
from cited c left join reader_events e on e.event_id = c.event_id
"""
_DECIDED = """
select action, reason from memory_proposals where reader_id = %s order by created_at
"""
_READ = """
select c.event_id::text, c.run_id::text, (select count(*)::int from memory_proposals p
  where p.run_id = c.run_id and p.outcome = 'rejected') as refused
from memory_checkpoints c where c.reader_id = %s
"""


def score(sql: Sql, reader_id: Any, history: History, played: Mapping[str, Any]) -> dict[str, Any]:
    """The counts of one history. Each rate is made later, from the sums."""
    keys: dict[str, str] = played["keys"]
    steps = [s for s in history.steps if s.do in ("say", "correct") and s.topic and s.key in keys]
    gone = {s.key for s in history.steps if s.do == "delete"}
    counted = [s for s in steps if s.where != "private" and s.key not in gone]
    place = {keys[s.key]: i for i, s in enumerate(steps)}
    step_of = {keys[s.key]: s for s in steps}
    final = {s.topic: s.view for s in counted}
    expected = {(topic, view) for topic, view in final.items() if view is not None}

    rows = sql(_MEMORIES, reader_id)

    def newest(ids: Iterable[str]) -> str | None:
        return max((i for i in ids if i in place), key=place.__getitem__, default=None)

    def view_of(row: dict[str, Any]) -> tuple[str, str | None] | None:
        # A new version also names the words of the older one. Its own words give its view.
        event = newest(row["own"]) or newest(row["sources"])
        return (step_of[event].topic, step_of[event].view) if event else None

    active = [view_of(row) for row in rows if row["status"] == "active"]
    right = [v for v in active if v in expected]
    closed = [row for row in rows if row["closed_by"] == "run"]
    changed = {t for t in final if len({s.view for s in counted if s.topic == t}) > 1}
    state = Counter(active) == Counter(expected)

    false = 0
    for row in closed:
        old, new = newest(row["sources"]), newest(row["closing"])
        if old and new:  # An event that is gone tells nothing.
            other = step_of[old].topic != step_of[new].topic
            false += other or place[new] <= place[old]

    touched = {s.topic for s in steps if s.key in gone and s.topic in final}
    texts = {s.memory for s in counted}
    dead = {keys[k] for k in gone}
    lost = {s.memory for s in steps if s.key in gone} - texts
    read = {row["event_id"]: row for row in sql(_READ, reader_id)}
    known = {i for row in rows for i in [*row["sources"], *row["closing"]]}
    silent = refused = 0
    for s in counted:
        row = read.get(keys[s.key])
        if s.do != "say" or s.view is None or row is None or keys[s.key] in known:
            continue
        later = [
            o for o in counted if o.topic == s.topic and place[keys[o.key]] > place[keys[s.key]]
        ]
        if any(read.get(keys[o.key], {}).get("run_id") == row["run_id"] for o in later):
            continue  # The reader changed the view in the same batch. Only the last one counts.
        silent += not row["refused"]
        refused += bool(row["refused"])
    evidence = sql(_BAD_EVIDENCE, reader_id, reader_id)[0]
    return {
        "history": history.id,
        "expected": len(expected),
        "found": len(expected & set(right)),
        "active": len(active),
        "right": len(set(right)),
        "changed_topics": len(changed),
        "changed_right": sum(
            Counter(v for v in active if v and v[0] == t)
            == Counter(v for v in expected if v[0] == t)
            for t in changed
        ),
        "run_closings": len(closed),
        "false_closures": false,
        "missed_closures": sum(v is not None and v[1] != final.get(v[0]) for v in active),
        "deletions": len(gone),
        "residue": sum(row["text"] in lost or bool(dead & {*row["sources"]}) for row in rows),
        "over_deletion": sum(t not in touched and (t, v) not in active for t, v in expected)
        if gone
        else 0,
        "to_rebuild": sum(t in touched for t, _ in expected),
        "rebuilt": sum(t in touched and (t, v) in active for t, v in expected),
        "ordered": int(_out_of_order(history)),
        "ordered_right": int(_out_of_order(history) and state),
        "state_right": int(state),
        "evidence": evidence["cited"],
        "bad_evidence": evidence["bad"],
        "statements": sum(s.do == "say" and s.view is not None for s in counted),
        "silent_loss": silent,
        "refused_with_record": refused,
        "outcomes": list(played["outcomes"]),
        "shown": [[row["status"], row["text"]] for row in rows],
        "decided": [[p["action"], p["reason"]] for p in sql(_DECIDED, reader_id)],
    }


def _out_of_order(history: History) -> bool:
    """A free statement is read before an older one about its topic, which has another view."""
    waiting: dict[str, str] = {}
    for step in history.steps:
        if step.do == "end":
            waiting = {}
        elif step.do == "say" and step.where == "session":
            waiting[step.topic] = step.view
        elif step.do == "say" and waiting.get(step.topic, step.view) != step.view:
            return True
    return False


RATES = {
    "formation_precision": ("right", "active"),
    "formation_recall": ("found", "expected"),
    "revision_accuracy": ("changed_right", "changed_topics"),
    "false_closures": ("false_closures", "run_closings"),
    "missed_closures": ("missed_closures", "active"),
    "deletion_residue": ("residue", "deletions"),
    "over_deletion": ("over_deletion", "deletions"),
    "reconstruction": ("rebuilt", "to_rebuild"),
    "temporal_correctness": ("ordered_right", "ordered"),
    "state_correctness": ("state_right", "histories"),
    "bad_evidence": ("bad_evidence", "evidence"),
    "silent_loss": ("silent_loss", "statements"),
    "refused_with_record": ("refused_with_record", "statements"),
}


def summary(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Each metric as a count, its base and the rate. No base, no rate: it is not a zero."""

    def total(name: str) -> int:
        return len(rows) if name == "histories" else sum(row[name] for row in rows)

    return {
        metric: {"n": total(part), "of": total(base), "rate": _rate(total(part), total(base))}
        for metric, (part, base) in RATES.items()
    }


def _rate(part: int, base: int) -> float | None:
    return round(part / base, 4) if base else None


# The report -------------------------------------------------------------------------------------


class MixedModes(ValueError):
    """A scripted number and a live number say different things. They never stand for each other."""


@dataclass(slots=True)
class Report:
    mode: Mode
    manifest: dict[str, Any]
    rows: list[dict[str, Any]] = field(default_factory=list)
    failures: list[dict[str, str]] = field(default_factory=list)
    cost_inr: float = 0.0
    stopped: str | None = None  # Why the run ended before its last history.

    def __post_init__(self) -> None:
        if self.mode not in MODES or self.manifest.get("mode") != self.mode:
            raise MixedModes(f"The manifest and the report disagree on the mode: {self.mode}")

    def as_dict(self) -> dict[str, Any]:
        self.__post_init__()
        return {**asdict(self), "metrics": summary(self.rows)}

    @classmethod
    def load(cls, data: Mapping[str, Any]) -> Report:
        if "mode" not in data:
            raise MixedModes("A result without a mode is not a result.")
        if any("history" not in row for row in data["rows"]):
            raise ValueError("This is not a run over histories.")
        return cls(**{k: v for k, v in data.items() if k != "metrics"})


def merge(reports: Sequence[Report]) -> Report:
    """Join parts of one run. Another mode, code, prompt, model or data set is another run."""
    first = reports[0]
    if len({r.mode for r in reports}) > 1:
        raise MixedModes("Scripted and live results cannot be one report.")
    fixed = [k for k in first.manifest if k != "date"]
    for other in reports[1:]:
        if different := [k for k in fixed if other.manifest.get(k) != first.manifest[k]]:
            raise ValueError(f"These results are not from one run: {', '.join(different)}")
    return Report(
        first.mode,
        first.manifest,
        [row for r in reports for row in r.rows],
        [f for r in reports for f in r.failures],
        sum(r.cost_inr for r in reports),
        next((r.stopped for r in reports if r.stopped), None),
    )


def render(report: Report, expect: Mode | None = None) -> str:
    """The table for a person. The mode stands in the first line and beside each number."""
    report.__post_init__()
    if expect and expect != report.mode:
        raise MixedModes(f"This is a {report.mode} result. It cannot be shown as {expect}.")
    model = report.manifest["model"]
    lines = [
        f"mode: {report.mode} | model: {model} | commit: {report.manifest['commit'][:10]}"
        f"{' (changed files)' if report.manifest['dirty'] else ''}",
        f"histories: {len(report.rows)} | failures: {len(report.failures)}"
        f" | cost: {report.cost_inr:.4f} INR"
        + (f" | STOPPED EARLY: {report.stopped}" if report.stopped else ""),
    ]
    for name, m in summary(report.rows).items():
        rate = "no case" if m["rate"] is None else f"{100 * m['rate']:.1f}%"
        lines.append(f"{report.mode:<9}{name:<24}{m['n']:>5} of {m['of']:<5}{rate:>9}")
    return "\n".join(lines)


def manifest(mode: Mode, settings: Settings, data: Any, script: str = "scripted") -> dict[str, Any]:
    """Everything that a second person needs to run it again."""
    names = ("DREAM", "MEANING_CHECK", "TAKE_BACK", "RELATION")
    files = [getattr(prompts, f"{name}_PROMPT") for name in names]
    live = mode == "live"
    return {
        "mode": mode,
        "commit": _git("rev-parse", "HEAD"),
        "dirty": bool(_git("status", "--porcelain")),
        "flags": {
            name: getattr(settings, name)
            for name in sorted(type(settings).model_fields)
            if name.startswith("memory_")
        },
        "prompts": {name: _sha(prompts.load(name)) for name in files},
        "model": settings.chat_model if live else script,
        "embedding": settings.embedding_model if live else "bag-of-words",
        "temperature": 0.2 if live else None,  # `SarvamClient.chat` sets it.
        "seed": SEED,
        "dataset": _sha(json.dumps(data, sort_keys=True, ensure_ascii=False)),
        "lock": _sha((ROOT / "backend/uv.lock").read_text("utf-8")),
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _git(*args: str) -> str:
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True)  # noqa: S603, S607
    return done.stdout.strip()


def run_scripted(
    reader_for: Callable[[], Reader],
    sarvam: Any,
    sql: Sql,
    book: str,
    chosen: Sequence[History],
    settings: Settings,
    *,
    confused: bool = False,
) -> Report:
    """All histories with the scripted model. One reader for each, so no history sees another."""
    script = "scripted-confused" if confused else "scripted"
    data = [asdict(h) for h in chosen]
    report = Report("scripted", manifest("scripted", settings, data, script))
    for history in chosen:
        reader = reader_for()
        model = scripted_model(history.claims, history.corrected, confused=confused)

        def ready(model: Callable[[str], str] = model) -> None:
            sarvam.chat = [model] * 20

        ready()
        try:
            played = play(reader, history, book, ready)
            report.rows.append(score(sql, reader.id, history, played))
        except Exception as error:  # One broken history is a result too, and not a zero.
            failure = {"history": history.id, "error": f"{type(error).__name__}: {error}"[:300]}
            report.failures.append(failure)
    return report
