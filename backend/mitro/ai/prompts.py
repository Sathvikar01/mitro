"""Versioned prompt pack. A prompt file is immutable after release: change means a new file."""

from __future__ import annotations

from functools import cache
from pathlib import Path

from mitro.languages import LANGUAGES, texts

PROMPT_DIR = Path(__file__).resolve().parents[1] / "prompts"
ANSWER_PROMPT = "answer_v1"
# Only when the reader has a wish about the answers, or asks what they said before.
MEMORY_ANSWER_PROMPT = "answer_v5"
NOTE_CHECK_PROMPT = "note_check_v1"
CLAIM_CHECK_PROMPT = "claim_check_v1"
OWN_WORDS_PROMPT = "own_words_v1"
DREAM_PROMPT = "dream_v3"
MEANING_CHECK_PROMPT = "meaning_check_v1"
TAKE_BACK_PROMPT = "take_back_check_v1"
RELATION_PROMPT = "relation_check_v1"
REVIEW_PROMPT = "review_v2"
SHARED_CHECK_PROMPT = "shared_check_v1"
MOMENT_PROMPT = "moment_v1"
BRIEF_PROMPT = "brief_v1"
RECAP_PROMPT = "recap_v2"
THEME_CHECK_PROMPT = "theme_check_v1"
WORD_PROMPT = "word_v1"


TASKS = {
    "explain_selection": "answer the question about the selected words.",
    "translate_selection": (
        "translate the selected words into {language}, sentence by sentence. Do not explain, "
        "shorten or comment. Cite the selected passage."
    ),
    "ask_book": "answer the question from the passages.",
}


# Sentences that nobody asked for held most of the false statements (docs/experiments.md).
SHAPES = {
    "explain_selection": "1 to 3 short sentences in {language}. Explain only the selected words and"
    " what is asked, and stop. An extra event or detail is a mistake",
    "translate_selection": "the {language} translation of the selected words, and nothing else",
    "ask_book": "1 to 3 short sentences in {language}. Answer only what is asked, and stop. An"
    " extra event or detail is a mistake",
}


@cache
def load(name: str) -> str:
    return (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")


def answer_system_prompt(
    route: str, language: str, prompt: str = ANSWER_PROMPT, example: bool = False
) -> str:
    """`example` means that a wish of the reader asks for an example or a comparison."""
    name, script = LANGUAGES[language].name, LANGUAGES[language].script
    task = TASKS[route].format(language=name)
    shape = SHAPES[route].format(language=name)
    if example and route != "translate_selection":
        shape += ". Then one more sentence: the example or comparison that the <wish> asks for"
    return load(prompt).format(language=name, script=script, task=task, shape=shape)


# In the language of the reply. With an English example the model often answered in English.
_NARRATOR = texts("narrator")

_BRIEF_EXAMPLE = texts("brief_example")


def brief_system_prompt(language: str) -> str:
    spec = LANGUAGES[language]
    example_scene, example_question = _BRIEF_EXAMPLE[language]
    return load(BRIEF_PROMPT).format(
        language=spec.name,
        script=spec.script,
        scene=spec.scene_size,
        narrator=_NARRATOR[language],
        example_scene=example_scene,
        example_question=example_question,
    )


_RECAP_EXAMPLE = texts("recap_example")


def recap_system_prompt(language: str) -> str:
    spec = LANGUAGES[language]
    return load(RECAP_PROMPT).format(
        language=spec.name,
        script=spec.script,
        size=spec.recap_size,
        narrator=_NARRATOR[language],
        example=_RECAP_EXAMPLE[language],
    )


def word_system_prompt(language: str) -> str:
    """The prompt of the small card with the meaning of one word."""
    spec = LANGUAGES[language]
    shape = f"the usual {spec.name} word for it, of 1 to 4 words"
    if language == "en":
        shape = "a simpler English word or phrase for it, of 1 to 4 words"
    return load(WORD_PROMPT).format(language=spec.name, script=spec.script, shape=shape)
