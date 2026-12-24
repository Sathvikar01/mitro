"""Versioned prompt pack. A prompt file is immutable after release: change means a new file."""

from __future__ import annotations

from functools import cache
from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parents[1] / "prompts"
ANSWER_PROMPT = "answer_v1"

LANGUAGES = {
    "en": ("English", "Latin"),
    "kn": ("Kannada", "Kannada"),
    "hi": ("Hindi", "Devanagari"),
}

TASKS = {
    "explain_selection": "answer the question about the selected words.",
    "translate_selection": (
        "translate the selected words faithfully into {language}. The answer is only the "
        "translation, at any length the selection needs. Cite the selected passage."
    ),
    "ask_book": "answer the question from the passages.",
}


@cache
def load(name: str) -> str:
    return (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")


def answer_system_prompt(route: str, language: str) -> str:
    name, script = LANGUAGES[language]
    task = TASKS[route].format(language=name)
    return load(ANSWER_PROMPT).format(language=name, script=script, task=task)
