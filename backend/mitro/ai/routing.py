"""Deterministic request routing. No model decides which path a question takes."""

from __future__ import annotations

import re
from typing import Literal

from mitro.languages import NAMES, nfc, rule

Route = Literal["explain_selection", "translate_selection", "ask_book", "spoiler_request"]

# Narrow on purpose: only questions that ask for unread plot by their wording. Everything else
# goes to the model, where the prompt and the output checks apply.
_SPOILER = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bhow (?:does|do|will|did) (?:the |this )?(?:book|story|novel|it|everything)(?: all)?"
        r" (?:end|finish)",
        r"\bwhat (?:happens|will happen|is going to happen) (?:next|later|in the end"
        r"|at the end\b(?! of (?:this|the) (?:passage|paragraph|sentence)))",
        r"\bwhat happens (?:after this|in the next chapter|in the last chapter)",
        r"\b(?:tell|give|reveal|show)\b.{0,25}\b(?:ending|spoilers?|next chapter|last chapter)\b",
        r"\bwhat is the ending\b",
        r"ಮುಂದೆ ಏನ",
        # "What became of it in the end?" can be about a scene that the reader has read.
        r"(?:ಕೊನೆಯಲ್ಲಿ|ಕೊನೆಗೆ) ಏನ(?!ಾಯ)",
        r"(?:ಕಥೆ|ಪುಸ್ತಕ|ಕತೆ)\S* ಹೇಗೆ (?:ಮುಗಿ|ಕೊನೆ|ಅಂತ್ಯ)",
        r"(?:ಕಥೆಯ|ಪುಸ್ತಕದ|ಕತೆಯ) (?:ಅಂತ್ಯ|ಕೊನೆ)",
        r"ಮುಂದಿನ ಅಧ್ಯಾಯ",
        r"आगे क्या (?:हो|हु)",
        r"(?:अंत|आखिर|आख़िर) में क्या(?! (?:हुआ|हुई|हुए|मिला))",
        r"(?:कहानी|किताब|पुस्तक) (?:कैसे|का) (?:खत्म|ख़त्म|समाप्त|अंत)",
        r"अगले अध्याय",
        rule("spoiler"),
    )
]
_TRANSLATE = re.compile(
    r"\btranslat(?:e|ion)\b|ಅನುವಾದ|ಭಾಷಾಂತರ|अनुवाद|तर्जुमा"
    rf"|{rule('translate')}"
    rf"|\b(?:in|into) (?:{NAMES})\b.{{0,12}}(?:please|\?|$)",
    re.IGNORECASE,
)


def choose_route(
    question: str, *, has_selection: bool, finished: bool, preset: str | None = None
) -> Route:
    question = nfc(question)
    if not finished and preset is None and any(p.search(question) for p in _SPOILER):
        return "spoiler_request"
    if has_selection:
        if preset == "translate" or (preset is None and _TRANSLATE.search(question)):
            return "translate_selection"
        return "explain_selection"
    return "ask_book"
