"""How long a reader wants quiet. Plain rules, no model.

The whole text must be the wish. "She needs a break for three days" is a thought about the book.
"""

from __future__ import annotations

import re
import unicodedata

USUAL_DAYS = 7
MAX_DAYS = 30

_NUMBERS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "a couple of": 2, "three": 3, "a few": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "ten": 10,
    "ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5, "ಆರು": 6, "ಏಳು": 7, "ಹತ್ತು": 10,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5, "छह": 6, "सात": 7, "दस": 10,
}  # fmt: skip
_WORDS = "|".join(sorted(map(re.escape, _NUMBERS), key=len, reverse=True))
_SPAN = (
    rf"(?P<count>\d{{1,3}}|{_WORDS})\s+(?:(?P<month>months?|ತಿಂಗಳು?|महीन[ेा])"
    r"|(?P<week>weeks?|ವಾರ(?:ಗಳು?)?|हफ़?्त[ेा]|सप्ताह)|days?|ದಿನ(?:ಗಳು?)?|दिन(?:ों)?)"
)


def _rule(*wishes: str) -> re.Pattern[str]:
    whole = "|".join(wishes)
    # Hindi can write one letter in two ways. NFC makes them the same.
    return re.compile(unicodedata.normalize("NFC", rf"\W*(?:{whole})\W*"), re.IGNORECASE)


_MESSAGES = r"(?:\s+(?:the|these|all|any|more|my|me|sending|messaging|messages?|reminders?|it))*"
_TODAY = _rule(
    r"not (?:today|tonight|now)",
    r"(?:(?:maybe|ask me|remind me|message me|i(?:'| wi)?ll read)\s+)?(?:later|tomorrow)",
    rf"(?:no|pause|skip|stop|mute){_MESSAGES}\s+(?:(?:for|until|till)\s+)?(?:today|tonight|now"
    r"|tomorrow)",
    r"i(?:'m| am) (?:(?:too|very|so) )?busy(?: today| tonight| now)?",
    r"i (?:can'?t|cannot|won'?t|will not) read (?:today|tonight|now)",
    r"(?:ಇವತ್ತು|ಇಂದು|ಈಗ)\s+(?:ಓದಲು\s+)?(?:ಬೇಡ|ಆಗಲ್ಲ|ಆಗುವುದಿಲ್ಲ|ಓದಲ್ಲ)",
    r"(?:ನಾಳೆ|ಆಮೇಲೆ)(?:\s+(?:ನೆನಪಿಸಿ|ನೆನಪಿಸು|ಓದುತ್ತೇನೆ|ನೋಡೋಣ))?",
    r"(?:आज|अभी)\s+(?:नहीं|मत|रहने दो)(?:\s+पढ़(?:ूँगा|ूँगी|ूंगा|ूंगी))?",
    r"(?:कल|बाद में)(?:\s+(?:याद दिलाना|याद दिलाओ|याद दिलाइए|पढ़ूँगा|पढ़ूँगी|पढ़ूंगा|पढ़ूंगी))?",
)
_DAYS = _rule(
    rf"(?:please\s+)?(?:(?:pause|mute|stop|skip){_MESSAGES}|no{_MESSAGES}\s+(?:messages?|reminders?)"
    r"|(?:be |stay |keep )?quiet|(?:i (?:need|want) |take |taking )?a (?:break|pause))"
    rf"\s+(?:for\s+)?(?:the\s+)?(?:next\s+)?{_SPAN}",
    rf"{_SPAN.replace('?P<', '?P<kn_')}(?:\s+(?:ಕಾಲ|ಮಟ್ಟಿಗೆ|ತನಕ))?(?:\s+(?:ಸಂದೇಶ|ಮೆಸೇಜ್))?"
    r"\s+(?:ಬೇಡ|ನಿಲ್ಲಿಸಿ|ನಿಲ್ಲಿಸು|ವಿರಾಮ)",
    rf"{_SPAN.replace('?P<', '?P<hi_')}(?:\s+(?:तक|के लिए))?(?:\s+(?:मैसेज|संदेश))?"
    r"\s+(?:नहीं|मत भेजो|मत भेजना|मत भेजिए|बंद करो|बंद कीजिए|रोक दो|रोकिए|रुको|रुकिए)",
)
_USUAL = _rule(
    rf"(?:please\s+)?(?:pause|mute){_MESSAGES}(?:\s+please)?",
    r"(?:i (?:need|want) |take |taking )a (?:break|pause)",
    r"(?:ಸಂದೇಶಕ್ಕೆ\s+)?ವಿರಾಮ(?:\s+(?:ಬೇಕು|ಕೊಡಿ))?",
)
_AGAIN = _rule(
    r"(?:please\s+)?(?:resume|unpause)(?:\s+(?:the|my|these|sending|messages?|reminders?))*",
    r"(?:please\s+)?(?:start|send|turn on|continue)(?:\s+(?:the|my|these|sending|me))*"
    r"\s+(?:messages?|reminders?)(?:\s+again)?",
    r"(?:start|message me|remind me|write to me) again",
    r"ಮತ್ತೆ\s+(?:ಸಂದೇಶ(?:ಗಳನ್ನು)?\s+)?(?:ಕಳುಹಿಸಿ|ಕಳಿಸಿ|ಶುರು ಮಾಡಿ|ಪ್ರಾರಂಭಿಸಿ)",
    r"(?:(?:मैसेज|संदेश)\s+)?(?:फिर से|दोबारा)\s+(?:(?:मैसेज|संदेश)\s+)?"
    r"(?:शुरू करो|शुरू करें|शुरू कीजिए|भेजो|भेजें|भेजिए)",
)


def pause_days(text: str) -> int | None:
    """For how many days, with today as the first one. None when the text is not about that."""
    text = unicodedata.normalize("NFC", text.replace("’", "'"))
    if match := re.fullmatch(r"/pause\b\D*(\d{0,4}).*", text, re.IGNORECASE | re.DOTALL):
        return _within(int(match[1] or USUAL_DAYS))
    if _TODAY.fullmatch(text):
        return 1
    if match := _DAYS.fullmatch(text):
        said = {name.split("_")[-1]: words for name, words in match.groupdict().items() if words}
        count = said["count"].lower()
        length = 30 if "month" in said else 7 if "week" in said else 1
        return _within(length * (_NUMBERS.get(count) or int(count)))
    return USUAL_DAYS if _USUAL.fullmatch(text) else None


def wants_again(text: str) -> bool:
    return bool(_AGAIN.fullmatch(unicodedata.normalize("NFC", text)))


def _within(days: int) -> int:
    return max(1, min(days, MAX_DAYS))


_QUIET = {
    "en": (
        "No more messages today. The next one can come tomorrow.",
        "No messages for {days} days. Send /resume if you want them again before that.",
    ),
    "kn": (
        "ಇವತ್ತು ಇನ್ನು ಸಂದೇಶ ಇಲ್ಲ. ಮುಂದಿನದು ನಾಳೆ ಬರಬಹುದು.",
        "{days} ದಿನ ಸಂದೇಶ ಬರುವುದಿಲ್ಲ. ಅದಕ್ಕೂ ಮೊದಲು ಬೇಕಾದರೆ /resume ಕಳುಹಿಸಿ.",
    ),
    "hi": (
        "आज और कोई मैसेज नहीं। अगला कल आ सकता है।",
        "{days} दिन तक कोई मैसेज नहीं आएगा। उससे पहले चाहिए, तो /resume भेजें।",
    ),
}


def quiet_text(days: int, language: str) -> str:
    one, more = _QUIET[language]
    return one if days == 1 else more.format(days=days)
