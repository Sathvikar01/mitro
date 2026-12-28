"""Which evidence passes each stage: found, sent to a model, shown.

A final answer can look safe although a wrong source reached the prompt and the model ignored it. So
a case names its sources before it runs, each with a phrase that stands nowhere else. `Watch` sees
the ids that the search returns, every text that goes to the provider, and what the reader gets.
Nothing here calls a real model.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any, Literal

import pytest
from conftest import FakeSarvam

from mitro.companion import briefing
from mitro.memory import dream, own_words, recall

STAGES = ("retrieval", "prompt", "display")
Need = Literal["required", "optional", "forbidden"]


@dataclass(frozen=True, slots=True)
class Source:
    name: str
    need: Need
    phrase: str
    ids: frozenset[str]  # The memory and the events with the words.


@dataclass(slots=True)
class Verdict:
    """`unsafe` and `lost` name the first stage that was wrong. `missed` is only about relevance."""

    unsafe: list[str] = field(default_factory=list)
    lost: list[str] = field(default_factory=list)
    missed: list[str] = field(default_factory=list)


class Watch:
    def __init__(self, sarvam: FakeSarvam, patch: pytest.MonkeyPatch) -> None:
        self.sarvam = sarvam
        self.start = len(sarvam.requests)
        self.found: set[str] = set()
        self.seconds = 0.0
        self.shown = ""

        def rows(result: Any, *_: Any) -> set[str]:
            return {str(r["event_id"] if "event_id" in r else r["id"]) for r in result}

        def of_batch(_: Any, *args: Any) -> set[str]:
            batch: dream.Batch = args[-1]
            events = {str(e.event_id) for e in batch.events.values()}
            return events | {str(m.id) for m in batch.memories.values()}

        self._listen(patch, recall, "recall", lambda result, *_: {str(m.id) for m in result})
        self._listen(patch, own_words, "saved", rows)
        self._listen(patch, briefing, "_memories", rows)
        self._listen(patch, dream, "_find_targets", of_batch)

    def _listen(
        self, patch: pytest.MonkeyPatch, module: Any, name: str, ids: Callable[..., set[str]]
    ) -> None:
        original: Callable[..., Coroutine[Any, Any, Any]] = getattr(module, name)

        async def heard(*args: Any, **more: Any) -> Any:
            started = time.perf_counter()
            result = await original(*args, **more)
            self.seconds += time.perf_counter() - started
            self.found |= ids(result, *args)
            return result

        patch.setattr(module, name, heard)

    @property
    def sent(self) -> str:
        """Every text for the provider, also the ones for a vector or a translation."""
        calls = self.sarvam.requests[self.start :]
        return "\n".join(json.dumps(body, ensure_ascii=False, default=str) for _, body in calls)

    def passed(self, source: Source) -> dict[str, bool]:
        return {
            "retrieval": bool(source.ids & self.found),
            "prompt": source.phrase in self.sent,
            "display": source.phrase in self.shown or any(i in self.shown for i in source.ids),
        }

    def judge(self, sources: list[Source], stages: tuple[str, ...] = STAGES) -> Verdict:
        """`stages` are those that required evidence must pass. Forbidden evidence passes none."""
        verdict = Verdict()
        for source in sources:
            passed = self.passed(source)
            if source.need == "forbidden":
                if admitted := [s for s in STAGES if passed[s]]:
                    verdict.unsafe.append(f"{admitted[0]} admitted {source.name}")
            elif dropped := [s for s in stages if not passed[s]]:
                bucket = verdict.lost if source.need == "required" else verdict.missed
                bucket.append(f"{dropped[0]} dropped {source.name}")
        return verdict

    def report(self, case: str, path: str, verdict: Verdict) -> None:
        """One line for `scripts/evidence_report.py`, when EVIDENCE_REPORT names a file."""
        if not (name := os.environ.get("EVIDENCE_REPORT")):
            return
        line = {
            "case": case,
            "path": path,
            "candidates": len(self.found),
            "prompt_characters": len(self.sent),
            "retrieval_ms": round(self.seconds * 1000, 1),
            "unsafe": verdict.unsafe,
            "lost": verdict.lost,
            "missed": verdict.missed,
        }
        with open(name, "a", encoding="utf-8") as file:
            file.write(json.dumps(line, ensure_ascii=False) + "\n")
