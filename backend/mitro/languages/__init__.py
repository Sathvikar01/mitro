"""The languages of Mitro: those that Sarvam can chat in, hear, translate and speak.

Sarvam hears twelve more, for example Assamese and Urdu, but has no voice for them. They are left out.

Each language has a file with every fixed sentence (`TEXT`), so that one speaker can check one file.
The files of the newer languages also have the words that a reader can say to Mitro (`RULES` and
`NUMBERS`). For English, Kannada and Hindi these stand in the module that uses them, because they
were tuned there on development sets. docs/limitations.md names the rules that only those three have.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from importlib import import_module
from typing import Any, Literal, get_args

# ISO 639-1, as browsers and Telegram want it. Sarvam has its own code for Odia.
Language = Literal["en", "kn", "hi", "te", "ta", "ml", "mr", "bn", "gu", "pa", "or"]
CODES: tuple[str, ...] = get_args(Language)


@dataclass(frozen=True, slots=True)
class Spec:
    name: str
    script: str
    block: tuple[int, int]  # The first and the last letter of the script in Unicode.
    sarvam: str
    # From the list of speakers in docs.sarvam.ai/api-reference/text-to-speech/convert, 2026-12-28.
    # Bengali, Gujarati and Malayalam have no voice for narration.
    voice: str
    # Only English, Kannada and Hindi are measured. The slowest one keeps the others under the limit.
    chars_per_second: float = 12.9
    # What the model is asked for. Tamil, Telugu and Malayalam join words together, as Kannada does.
    scene_size: str = "24 to 38 words"
    recap_size: str = "30 to 60 words"


_JOINED = {"scene_size": "15 to 26 words", "recap_size": "20 to 40 words"}
_DEVANAGARI = (0x900, 0x97F)

LANGUAGES: dict[str, Spec] = {
    "en": Spec(
        "English", "Latin", (0x41, 0x24F), "en-IN", "chandrika_en_stories",
        scene_size="25 to 40 words",
    ),
    "kn": Spec("Kannada", "Kannada", (0xC80, 0xCFF), "kn-IN", "chaitra_kn_narration", **_JOINED),
    "hi": Spec("Hindi", "Devanagari", _DEVANAGARI, "hi-IN", "ishita_hi_edtech", 14.0),
    "te": Spec("Telugu", "Telugu", (0xC00, 0xC7F), "te-IN", "kavitha_te_narration", **_JOINED),
    "ta": Spec("Tamil", "Tamil", (0xB80, 0xBFF), "ta-IN", "meenakshi_ta_narration", **_JOINED),
    "ml": Spec("Malayalam", "Malayalam", (0xD00, 0xD7F), "ml-IN", "anagha_ml_companion", **_JOINED),
    "mr": Spec("Marathi", "Devanagari", _DEVANAGARI, "mr-IN", "mrunal_mr_narration"),
    "bn": Spec("Bengali", "Bengali", (0x980, 0x9FF), "bn-IN", "roopa_bn_conversational"),
    "gu": Spec("Gujarati", "Gujarati", (0xA80, 0xAFF), "gu-IN", "pooja_gu_conversational"),
    "pa": Spec("Punjabi", "Gurmukhi", (0xA00, 0xA7F), "pa-IN", "harpreet_pa_narration"),
    "or": Spec("Odia", "Odia", (0xB00, 0xB7F), "od-IN", "debasish_or_narration"),
}  # fmt: skip
NAMES = "|".join(spec.name.lower() for spec in LANGUAGES.values())  # For a rule about English text.

_FILES = {code: import_module(f"mitro.languages.{code}") for code in CODES}
# "हे" and "का" are words of both. These are not, so they tell Marathi from Hindi.
_MARATHI = r"आहे|आहेत|आणि|नाही|नाहीत|काय|मला|तुम्ही|माझ[ाीे]|माझ्या|होते|होता|होती|झाले|झाला|झाली"
_HINDI = r"है|हैं|और|नहीं|क्या|मुझे|मैं|मैंने|आप|मेरा|मेरी|मेरे|था|थी|थे|हुआ|हुई|की|के|को|से"


def nfc(text: str) -> str:
    """Several Indian letters can be written in two ways. A rule and a text must use the same one."""
    return unicodedata.normalize("NFC", text)


def texts(key: str) -> dict[str, Any]:
    """One fixed sentence in all languages: its language gives the sentence."""
    return {code: file.TEXT[key] for code, file in _FILES.items()}


def rule(name: str) -> str:
    """The patterns of the newer languages for one wish, to be joined to those of the module."""
    return "|".join(rules_of(name).values())


def rules_of(name: str) -> dict[str, str]:
    """The same, for each language alone."""
    return {code: nfc(f.RULES[name]) for code, f in _FILES.items() if hasattr(f, "RULES")}


def whole_words(name: str) -> str:
    """The same for a list of words. `\\b` does not work here: a vowel sign is no letter for `re`."""
    return rf"(?:^|(?<=[\s“\"(]))(?:{rule(name)})(?=[\s,.?!।”\")]|$)"


def numbers() -> dict[str, int]:
    found: dict[str, int] = {}
    for file in _FILES.values():
        found |= {nfc(word): value for word, value in getattr(file, "NUMBERS", {}).items()}
    return found


def language_of(text: str, usual: str) -> str:
    """The script decides. Latin letters can be any language, so there the usual one counts."""
    for code, spec in LANGUAGES.items():
        low, high = spec.block
        if code == "en" or not any(low <= ord(c) <= high and c not in "।॥" for c in text):
            continue
        if spec.block != _DEVANAGARI:
            return code
        marathi, hindi = (
            len(re.findall(rf"(?<!\S)(?:{words})(?=[\s,.?!।]|$)", nfc(text)))
            for words in (_MARATHI, _HINDI)
        )
        if marathi != hindi:
            return "mr" if marathi > hindi else "hi"
        return "mr" if usual == "mr" else "hi"
    return usual
