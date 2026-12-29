"""Export blind prompts, then score independent selections through real intent parsers."""

import asyncio
import json
import os
from pathlib import Path

from recall_lab import ROOT, baseline

from mitro.ai.answers import MAX_OWN_WORDS
from mitro.ai.sarvam import CallLog
from mitro.memory import intent, when

FIXTURES = Path(__file__).parents[1] / "evals/recall/evolution"
OLD_INTENT = "ab967143acac7143b1331380b9eb00caba84870013838c84d1530725c0413350"
OLD_WHEN = "8f8aa4d9ffec668ca94ddcb3798be318f7fe5fdc3a68dfb4eac4a110c7756510"


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


class Selector:
    def __init__(self, response):
        self.response = response

    async def chat(self, messages, log, **options):
        self.system, self.prompt = [m["content"] for m in messages]
        if not self.response:
            return ""
        question, thing, which, refs = self.response
        assert which in ("all", "first", "last")
        assert all(isinstance(i, int) and 1 <= i <= 8 for i in refs)
        return "\n".join(
            [
                f"QUESTION: {question}",
                f"THING: {thing}",
                f"WHICH: {which}",
                *(f"M{i} | {'YES' if i in refs else 'NO'}" for i in range(1, 9)),
            ]
        )


async def run(tmp_path, export):
    original = baseline(tmp_path, "intent", OLD_INTENT)
    old_clock = baseline(tmp_path, "when", OLD_WHEN)
    report = {}
    for arm in ("a", "b"):
        inputs = {}
        labels = {} if export else load(FIXTURES / f"{arm}.json")
        for book in ("alice", "jungle"):
            data = load(FIXTURES.parent / f"{book}.json")
            data["diary"] = {str(i): text for i, text in enumerate(data["diary"], 1)}
            questions = load(FIXTURES / "probes.json")[book]
            candidates = load(FIXTURES / "candidates.json")
            saved = load(ROOT / f"mitro-evo-blind-change-{book}-0.json") if export else None
            for i, (question, gold) in enumerate(questions):
                key = f"{book}-{i + 1}"
                new = (i % 2 == 0) == (arm == "a")
                side = "new" if new else "old"
                judge, clock = (intent, when) if new else (original, old_clock)
                # Replaying labels against a different ordering would score the wrong notes.
                ids = saved["pairs"][i][side]["ids"] if export else candidates[key][side]
                rows = [
                    {
                        "event_id": k,
                        "words": data["diary"][k],
                        "about": None,
                        "chapter_title": None,
                        "event_type": "REFLECTION_RECORDED",
                    }
                    for k in ids
                ]
                selector = Selector(None if export else labels[key])
                result = await judge.judge(
                    selector, CallLog(), question, "", rows, clock.asks_first(question)
                )
                inputs[key] = selector.prompt
                if export:
                    continue
                assert result is not None
                chosen = result.limited(question, MAX_OWN_WORDS) if new else result.chosen[-3:]
                actual = [r["event_id"] for r in chosen]
                expected = sorted(map(str, gold), key=int)
                assert set(actual) <= set(ids) and len(actual) <= 3
                report.setdefault(key, {"gold": expected})[side] = {
                    "candidates": ids,
                    "selected": actual,
                    "route": result.asks,
                    "trigger": judge.can_be_about_reader(question),
                    "all": set(expected) <= set(ids),
                    "exact": set(expected) == set(actual),
                }
        if export:
            # No source IDs, gold, algorithm labels, or alternative prompts in either packet.
            packet = {"system": selector.system, "inputs": inputs}
            (ROOT / f"mitro-select-{arm}.json").write_text(
                json.dumps(packet, ensure_ascii=False), encoding="utf8"
            )
        else:
            assert labels.keys() == inputs.keys()
    if report:
        (ROOT / "mitro-evolution-scores.json").write_text(
            json.dumps(report, indent=2), encoding="utf8"
        )
        for side in ("old", "new"):
            values = [v[side] for v in report.values()]
            print(side, {k: sum(row[k] for row in values) for k in ("all", "exact", "trigger")})


def test_blind(tmp_path):
    asyncio.run(run(tmp_path, os.getenv("RECALL_EXPORT") == "1"))


def test_routing(tmp_path):
    """Measure the gate separately. Use the English input itself as its reformulation."""
    data = load(FIXTURES / "routing.json")
    counts = {}
    for side, router in (("old", baseline(tmp_path, "intent", OLD_INTENT)), ("new", intent)):
        counts[side] = {}
        for label, questions in data.items():
            rows = [(router.can_be_about_reader(q), router.asks_for([q], q)) for q in questions]
            counts[side][label] = {
                "n": len(rows),
                "triggered": sum(sign for sign, _ in rows),
                "sent_to_memory": sum(sign and route != "book" for sign, route in rows),
            }
    (ROOT / "mitro-routing-scores.json").write_text(json.dumps(counts, indent=2), encoding="utf8")
    print(counts)


def test_existing_intents(tmp_path):
    """Existing labels cover English, Hindi, Kannada and mixed questions. Measure gate only."""
    data = load(FIXTURES.parents[1] / "memory/phase-6-1-closure/intent-dev.json")
    report = {}
    for side, router in (("old", baseline(tmp_path, "intent", OLD_INTENT)), ("new", intent)):
        totals = {}
        for questions in data["questions"].values():
            for question, _language, kind, *_ in questions:
                group = totals.setdefault(kind, {"n": 0, "triggered": 0})
                group["n"] += 1
                group["triggered"] += int(router.can_be_about_reader(question))
        report[side] = totals
    (ROOT / "mitro-existing-routing.json").write_text(json.dumps(report), encoding="utf8")
    print(report)
