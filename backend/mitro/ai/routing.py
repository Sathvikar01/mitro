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
        r"\bwho (?:all )?(?:\w+ ){0,2}(?:dies?|survives?|wins?|lives|marries|did it)\b.{0,20}"
        r"\b(?:at|in|by) the end\b(?! of (?:this|the) (?:passage|paragraph|sentence|chapter))",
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
# "A recap without spoilers" and "do not tell me the ending" ask for the opposite. These words are
# taken out before the rules above look, so the rest of the question still counts: "no spoilers, but
# who dies at the end?" stays a request.
_LATER = (
    r"(?:spoil\w*(?: (?:it|this|anything|the \w+))?|ending|next chapter|last chapter"
    r"|what (?:happens|will happen) (?:next|later|in the end|at the end|after this)"
    r"|how (?:it|this|everything|the \w+)(?: all)? ends?)"
)
_NO_SPOILERS = re.compile(
    rf"\b(?:(?:without|avoid(?:ing)?|no)(?: \w+){{0,3}}?"
    r"|(?<!why )(?:don['’]?t|do not|never|please not)"
    r"(?: \w+)?? (?:tell|give|reveal|show|include|mention|say|spoil)(?: \w+){0,2}?)"
    rf" {_LATER}\b"
    r"|\b(?:don['’]?t|do not|never|without) spoil(?:ing)?\b(?: (?:it|this|anything|the \w+))?"
    # Kannada: the thing, then "without telling" or "do not tell".
    r"|(?:(?:(?:ಕಥೆಯ|ಪುಸ್ತಕದ|ಕತೆಯ) )?(?:ಅಂತ್ಯ|ಕೊನೆ)|ಮುಂದೆ ಏನ|ಮುಂದಿನ ಅಧ್ಯಾಯ)\S*(?: [^\s,.?!]+){0,2}?"
    r" (?:ಹೇಳದೆ|ಹೇಳದೇ|ಹೇಳಬೇಡ|ತಿಳಿಸದೆ|ತಿಳಿಸದೇ|ತಿಳಿಸಬೇಡ)"
    # Hindi: the same, and "without" can also come first.
    r"|(?:(?:(?:कहानी|किताब|पुस्तक) का )?अंत|आगे क्या (?:हो|हु)|अगले अध्याय)\S*(?: [^\s,.?!।]+){0,3}?"
    r" (?:बिना|(?:मत|न|ना) (?:बता|बोल|कह|खोल))"
    r"|बिना (?:(?:कहानी|किताब|पुस्तक) का )?अंत (?:बताए|बताये|खोले)",
    re.IGNORECASE,
)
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
    asked = _NO_SPOILERS.sub(" ", question)
    if not finished and preset is None and any(p.search(asked) for p in _SPOILER):
        return "spoiler_request"
    if has_selection:
        if preset == "translate" or (preset is None and _TRANSLATE.search(question)):
            return "translate_selection"
        return "explain_selection"
    return "ask_book"
