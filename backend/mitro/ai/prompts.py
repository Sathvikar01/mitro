"""Versioned prompt pack. A prompt file is immutable after release: change means a new file."""

from __future__ import annotations

from functools import cache
from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parents[1] / "prompts"
ANSWER_PROMPT = "answer_v1"
# Only when the reader has a wish about the answers, or asks what they said before.
MEMORY_ANSWER_PROMPT = "answer_v5"
NOTE_CHECK_PROMPT = "note_check_v1"
OWN_WORDS_PROMPT = "own_words_v1"
DREAM_PROMPT = "dream_v2"
BRIEF_PROMPT = "brief_v1"
RECAP_PROMPT = "recap_v1"
THEME_CHECK_PROMPT = "theme_check_v1"

LANGUAGES = {
    "en": ("English", "Latin"),
    "kn": ("Kannada", "Kannada"),
    "hi": ("Hindi", "Devanagari"),
}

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
    name, script = LANGUAGES[language]
    task = TASKS[route].format(language=name)
    shape = SHAPES[route].format(language=name)
    if example and route != "translate_selection":
        shape += ". Then one more sentence: the example or comparison that the <wish> asks for"
    return load(prompt).format(language=name, script=script, task=task, shape=shape)


# In the language of the reply. With an English example the model often answered in English.
_NARRATOR = {"en": "the narrator", "kn": "ನಿರೂಪಕರು", "hi": "कथावाचक"}

_BRIEF_EXAMPLE = {
    "en": (
        "Mira climbs to the lamp room and finds that the lamp has gone out. A lantern stands by the"
        " gate, and nobody is near it.",
        "Who left the lantern at the gate?",
    ),
    "kn": (
        "Mira ದೀಪದ ಕೋಣೆಗೆ ಹತ್ತಿ ಹೋದಳು, ಆದರೆ ದೀಪ ಆರಿಹೋಗಿತ್ತು. ಗೇಟಿನ ಬಳಿ ಒಂದು ಲಾಟೀನು ಇತ್ತು, ಅದರ ಹತ್ತಿರ ಯಾರೂ ಇರಲಿಲ್ಲ.",
        "ಗೇಟಿನ ಬಳಿ ಲಾಟೀನನ್ನು ಯಾರು ಇಟ್ಟರು?",
    ),
    "hi": (
        "Mira दीपक वाले कमरे में चढ़ी, पर दीपक बुझ चुका था। फाटक के पास एक लालटेन रखी थी और"
        " उसके पास कोई नहीं था।",
        "फाटक के पास लालटेन किसने रखी?",
    ),
}


def brief_system_prompt(language: str, scene: str) -> str:
    name, script = LANGUAGES[language]
    example_scene, example_question = _BRIEF_EXAMPLE[language]
    return load(BRIEF_PROMPT).format(
        language=name,
        script=script,
        scene=scene,
        narrator=_NARRATOR[language],
        example_scene=example_scene,
        example_question=example_question,
    )


_RECAP_EXAMPLE = {
    "en": "Mira climbs to the lamp room and finds that the lamp has gone out. She carries oil up"
    " the stairs and lights the lamp again.",
    "kn": "Mira ದೀಪದ ಕೋಣೆಗೆ ಹತ್ತಿ ಹೋಗುತ್ತಾಳೆ, ಆದರೆ ದೀಪ ಆರಿಹೋಗಿರುತ್ತದೆ. ಅವಳು ಮೆಟ್ಟಿಲು ಹತ್ತಿ ಎಣ್ಣೆ ತಂದು"
    " ದೀಪವನ್ನು ಮತ್ತೆ ಹಚ್ಚುತ್ತಾಳೆ.",
    "hi": "Mira दीपक वाले कमरे में चढ़ती है और देखती है कि दीपक बुझ चुका है। वह सीढ़ियों से तेल ऊपर लाती है"
    " और दीपक फिर से जलाती है।",
}


def recap_system_prompt(language: str, size: str) -> str:
    name, script = LANGUAGES[language]
    return load(RECAP_PROMPT).format(
        language=name,
        script=script,
        size=size,
        narrator=_NARRATOR[language],
        example=_RECAP_EXAMPLE[language],
    )
