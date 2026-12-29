"""What a question asks for: the book, the reader's own earlier words, or both.

Plain rules find the questions that can be about the reader. They find too many on purpose: "I
thought that she was asleep, is that right?" is about the book. One small call then decides, and
chooses among the saved words. A question without such a sign never pays for that call.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

from mitro.ai.prompts import OWN_WORDS_PROMPT, load
from mitro.ai.sarvam import CallLog, SarvamClient
from mitro.ai.validation import fitting
from mitro.memory.pick import inert
from mitro.memory.when import QUOTED, asks_change

Asks = Literal["book", "mine", "both"]

MAX_OUTPUT_TOKENS = 400
MAX_WORDS = 400  # Of one saved text.

_PAST = (
    r"(?:say|said|ask|asked|think|thought|wr[io]te|written|not(?:e|ed)|mention(?:ed)?|mark(?:ed)?"
    r"|feel|felt|like[d]?|tell|told|call(?:ed)?|compared?|wonder(?:ed)?|guess(?:ed)?|find|found"
    r"|highlight(?:ed)?|underlined?|react(?:ed)?|comment(?:ed)?|record(?:ed)?|predict(?:ed)?"
    r"|believed?|remark(?:ed)?|saved?|doubt(?:ed)?|confused|stuck|unsure|laugh(?:ed)?)"
)
_SIGNS = (
    # English
    rf"\b(?:did|have|had|was|were) (?:i|we)\b(?:\W+\w+){{0,3}}?\W+{_PAST}\b",
    rf"\bi(?:'ve|'d| have| had| was| did)?(?: \w+)?? (?:{_PAST})\b",
    r"\bmy (?:\w+ ){0,2}(?:questions?|notes?|thoughts?|reflections?|ideas?|opinions?|views?"
    r"|comments?|remarks?|words|guess|theory|highlights?|impressions?|reactions?|take|doubts?"
    r"|thinking|predictions?|expectations?|interpretations?|mind)\b",
    r"\b(?:do you )?remember (?:what|that|when|my|me)\b",
    r"\b(?:remind me|told you|tell you)\b",
    # Hindi, also in English letters
    r"मैंने|मैने|मैनें|मुझे .{0,40}(?:लगा|लगता|लगी|लगे) (?:था|थी|थे)|मैं .{0,60}(?:रहा|रही) (?:था|थी)",
    r"(?:मेरा|मेरी|मेरे) (?:\S+ ){0,3}(?:सवाल|नोट|विचार|राय|ख़याल|खयाल|ख्याल|बात|सोच|टिप्पणी|प्रश्न|शब्द)",
    r"\b(?:mai?ne|mainne|mainey|mein ne|main ne)\b|\bmujhe\b.{0,40}\blag[aie]+ th[aie]\b",
    r"\bmer[aei] (?:\w+ ){0,3}(?:sawa+l|note|vicha+r|ra+y|raa?i|khaya+l|baat|soch|comment|question"
    r"|opinion|thought|prashna?)s?\b",
    # Kannada, also in English letters
    r"(?:ಹೇಳಿದ್|ಹೇಳಿದೆ|ಹೇಳ್ದೆ|ಹೇಳ್ದ|ಕೇಳಿದ್|ಕೇಳಿದೆ|ಕೇಳ್ದೆ|ಬರೆದಿ|ಬರೆದೆ|ಬರ್ದಿ|ಬರ್ದೆ|ಅಂದಿದ್|ಅಂದ್ಕೊಂಡ|ಅಂದುಕೊಂಡ"
    r"|ಅಂದೆ|ಅನಿಸಿ|ಅನ್ನಿಸಿ|ಅನ್ಸಿ|ಅನ್ಸ್ತು|ಯೋಚಿಸಿದ್|ಯೋಚನೆ ಮಾಡಿದ್|ಗುರುತು|ಗುರುತಿಸಿದ್|ನೋಟ್|ಮಾರ್ಕ್|ಕಾಮೆಂಟ್|ಪ್ರಸ್ತಾಪಿಸಿದ್)",
    r"ನನ್ನ (?:\S+ ){0,3}(?:ಪ್ರಶ್ನೆ|ನೋಟ್|ಟಿಪ್ಪಣಿ|ಅಭಿಪ್ರಾಯ|ಅನಿಸಿಕೆ|ವಿಚಾರ|ಯೋಚನೆ|ಮಾತು|ಆಲೋಚನೆ)",
    r"\b(?:na+n[ue]?)\b.{0,80}\b(?:h[ea]+l[iy]?d\w*|k[ea]+l[iy]?d\w*|bar[ea]?d\w*|and[iu]?d\w*"
    r"|and[uk]?k\w*|an[in]?si\w*|yochi\w*|yochne|mad[iy]?d\w*|note|mark\w*|comment\w*)\b",
    r"\bnan(?:na|du)? (?:\w+ ){0,3}(?:prashne|note|tippani|abhipra+ya|anisike|yochane|question"
    r"|opinion|comment|thought|ma+tu)s?\b",
)
_ABOUT_READER = re.compile("|".join(_SIGNS), re.IGNORECASE)

# Readers describe experiences with an open vocabulary. Recognise the subject
# of a retrospective question instead of maintaining a list of every action.
# Seeing or missing part of the story still calls for evidence from the book.
_PERSONAL_PAST = re.compile(
    r"\b(?:what|when|why|how|who|where|which)(?: [\w'-]+){0,6} did i "
    r"(?!(?:just |already )?(?:read|see|miss|learn|encounter|stop reading|leave off)\b)"
    r"|\b(?:what|who|which)\b[^?.!]{0,100}\bremind(?:ed)? me of\b"
    r"|\b(?:how|why|when) (?:has|did) my [^?.!]{1,60}\b(?:change[sd]?|evolve[sd]?|shift(?:ed)?)\b"
    r"|\b(?:what|where|how|which|who) (?:was|were) my\b",
    re.IGNORECASE,
)


# The same, for one question that the model wrote in English. "Did Bimala say what I thought?" is
# about Bimala: there, "I" is not the subject of the question.
_KEPT = (
    r"(?:questions?|notes?|thoughts?|reflections?|ideas?|opinions?|views?|comments?|remarks?|words"
    r"|guess|theory|highlights?|impressions?|reactions?|take|doubts?"
    r"|comparison|statements?|feelings?|thinking|predictions?|expectations?|interpretations?|mind)"
)
_MINE = re.compile(
    rf"\b(?:did|have|had|was|were) i (?:\w+ ){{0,3}}?(?:{_PAST}|choose|chose|select)"
    rf"|\bmy (?:\w+ ){{0,3}}{_KEPT}\b"
    rf"|^\W*(?:what|which|where|when|how)(?: (?:is|are|was|were))? (?:(?:the|my|all) )?"
    rf"(?:(?:\w+ ){{0,2}}?(?:things?|ones?|lines?|sentences?|passages?|parts?|{_KEPT}) )?"
    rf"(?:that )?i (?:\w+ )?{_PAST}\b(?! (?:mean|say|refer|show|tell|is|are|was|were|does)\b)"
    r"|\b(?:did|have|had) i (?:\w+ )?(?:talk|speak|spoken|discuss|bring|brought)"
    r"|^\W*(?:what|how) do i (?:\w+ )?(?:think|feel)\b"
    rf"|\b(?:remind|tell) me (?:what|which|how|where) (?:\w+ ){{0,2}}?i (?:\w+ )?{_PAST}\b",
    re.IGNORECASE,
)
_COMPARES = re.compile(
    r"\bwas i (?:\w+ )?(?:right|wrong|correct)\b"
    rf"|\bam i (?:\w+ )?(?:right|wrong|correct)\b.*\bi {_PAST}"
    rf"|\b(?:like|as) i {_PAST}|\b(?:is|was|were|are) my (?:\w+ ){{0,3}}{_KEPT}\b.*"
    r"\b(?:right|wrong|correct|true)\b",
    re.IGNORECASE,
)
# "Who is the man I asked about?" needs the book, and the earlier words can show which man.
_REFERS = re.compile(rf"\b(?:the|that|this) (?:\w+ ){{1,4}}?i (?:\w+ )?{_PAST}\b", re.IGNORECASE)
# "What did I say", in the words of the reader. The English question sometimes loses the "I". All in
# one clause: "I read that she left, did she come back?" is about the book.
_H = r"(?:(?! कि )[^,।?.!])*"
_L = r"(?:(?! ki )[^,?.!])*"
_K = r"[^,?.!]*"
_SURE = re.compile(
    rf"मैंने {_H}(?:क्या|कौन){_H} (?:कह|पूछ|सोच|लिख|बोल|बता|चुन|नोट|मार्क|महसूस){_H} (?:था|थी|थे)(?:\W|$)"
    rf"|\bmai?ne\b{_L}\bkya\b{_L}\b(?:kah|keh|pu+[ck]?ch|soch|likh|bol|bata|chun|note|mark){_L}"
    r"\bth[aie]\b"
    rf"|ನಾನ(?:ು|ೇ){_K}(?:ಏನ|ಯಾವ){_K}ದ್ದೆ|ನಾನೇನು {_K}ದ್ದೆ|\bna+nu\b{_K}\by?enu?\b{_K}dde\b",
    re.IGNORECASE,
)
_WHOM = re.compile(r"(?:^|\s)(?:जिस|जिन|जो|jis|jin|jo)\w*\s", re.IGNORECASE)  # "The man that I ..."
# "This" is in the lines that the reader selected.
_POINTS = re.compile(r"\b(?:this|these|here|(?:the|that) (?:line|sentence|passage|part))\b", re.I)
_NO_THING = re.compile(
    r"^\W*(?:any|none|nothing|this|here|(?:the |selected |last |first |this )*(?:lines?|note|"
    r"question|thing|reading|chapter|book))\W*$|\bI\b"
)
_LINES = re.IGNORECASE | re.MULTILINE


@dataclass(frozen=True, slots=True)
class Judged:
    asks: Asks
    chosen: list[dict[str, Any]] = field(default_factory=list)
    days: str = ""  # The search looked only at these days.
    unclear: bool = False  # The question names a time that can be many days.

    def limited(self, question: str, limit: int) -> list[dict[str, Any]]:
        """Keep both ends of a change. Ordinary look-backs favour recent matches."""
        if len(self.chosen) > limit >= 2 and asks_change(question):
            return [self.chosen[0], *self.chosen[-(limit - 1) :]]
        return self.chosen[-limit:]


def can_be_about_reader(text: str) -> bool:
    """Whether a question, or its translation, can ask for the reader's own earlier words."""
    plain = QUOTED.sub(" ", text)
    return bool(_ABOUT_READER.search(plain) or _PERSONAL_PAST.search(plain))


async def judge(
    sarvam: SarvamClient,
    log: CallLog,
    question: str,
    selected: str,
    saved: list[dict[str, Any]],
    first: bool = False,
    always: bool = False,
) -> Judged | None:
    """What the question asks for, and the saved words that answer it. None: no usable reply.

    `first`: the question asks for the first time, so the oldest words that fit are the answer.
    `always`: the reader wants their words also when the question itself is about the book.
    """
    parts = [f"<question>\n{inert(question)}\n</question>"]
    change = asks_change(question)
    if change:
        parts.append(
            "For a comparison, check each point in time. Mark a note YES if it answers "
            "either part. Do not infer a change when only one part has evidence."
        )
    if selected:
        parts.append(f"<selected>\n{inert(selected)}\n</selected>")
    parts += [_block(f"M{i}", row) for i, row in enumerate(saved, start=1)]
    messages = [
        {"role": "system", "content": load(OWN_WORDS_PROMPT)},
        {"role": "user", "content": "\n\n".join(parts)},
    ]
    reply = await sarvam.chat(
        messages, log, prompt_version=OWN_WORDS_PROMPT, max_tokens=MAX_OUTPUT_TOKENS
    )
    questions = [q.strip() for q in re.findall(r"^\W*QUESTION\W*\d?\W*:(.*)$", reply, _LINES)]
    if not any(questions):
        return None
    kind = asks_for(questions, question)
    if kind == "book" and not always:
        return Judged(kind)
    parts_of = {
        name.upper(): value.strip()
        for name, value in re.findall(r"^\W*(THING|WHICH)\W*:(.*)$", reply, _LINES)
    }
    refs = fitting(reply)
    thing = parts_of.get("THING", "")
    here = [row for row in saved if selected and _same_place(_place(row), selected)]
    if here and any(_POINTS.search(q) for q in questions):
        chosen = here  # "What did I say about this line?"
    elif _NO_THING.search(thing) or not re.search(r"\w", thing):
        # "What did I ask before?" names nothing. "What did I say about this?" names the selection.
        chosen = [] if selected and any(_POINTS.search(q) for q in questions) else saved
    elif refs is None and saved:
        return None  # "Nothing is kept" would be false here.
    else:
        # A model may list the latest match first. Keep the original timeline.
        approved = set(refs or [])
        chosen = [row for i, row in enumerate(saved, start=1) if f"M{i}" in approved]
    if change:
        return Judged(kind, chosen)
    which = "first" if first else parts_of.get("WHICH", "").lower()
    mine = " ".join(q for q in questions if _MINE.search(q))
    if re.search(
        r"\b(?:did|have|had) i (?:\w+ )?ask|\bmy (?:\w+ ){0,2}question", mine, re.IGNORECASE
    ):
        which += " questions"
    if re.search(r"\b(?:mark|highlight|underline|choose|chose|select)", mine, re.IGNORECASE):
        which += " marked"
    return Judged(kind, _only(chosen, which))


def asks_for(questions: list[str], message: str = "") -> Asks:
    """The source for a message, from its questions in English."""
    plain = [QUOTED.sub(" ", q) for q in questions]
    mine = [bool(_MINE.search(q) or _PERSONAL_PAST.search(q)) for q in plain]
    message = QUOTED.sub(" ", message)
    if any(_COMPARES.search(q) for q in [*plain, message]) or (any(mine) and not all(mine)):
        return "both"
    if any(mine) or (_SURE.search(message) and not _WHOM.search(message)):
        return "mine"
    return "both" if any(_REFERS.search(q) for q in plain) else "book"


def _place(row: dict[str, Any]) -> str:
    """The lines of the book that the row is about. Of a marked line, these are its words."""
    marked = row["event_type"] == "PASSAGE_HIGHLIGHTED"
    return str(row["words"] if marked else row["about"] or "")


def _same_place(about: str, selected: str) -> bool:
    """Whether the words that a note is about are the selected words, or most of them."""
    one, two = (set(re.findall(r"\w+", text.lower())) for text in (about, selected))
    return bool(one and two) and len(one & two) >= 0.6 * min(len(one), len(two))


def _only(rows: list[dict[str, Any]], which: str) -> list[dict[str, Any]]:
    """The rows are in order of time."""
    if "questions" in which:  # A reader also says "what did I ask" about a remark.
        rows = [r for r in rows if r["event_type"] == "QUESTION_ASKED"] or rows
    if "marked" in which:
        marked = [r for r in rows if r["event_type"] == "PASSAGE_HIGHLIGHTED"]
        rows = marked or [r for r in rows if r["about"]]
    if "last" in which:
        return rows[-1:]
    return rows[:1] if "first" in which else rows


def _block(ref: str, row: dict[str, Any]) -> str:
    did = {"QUESTION_ASKED": "asked", "PASSAGE_HIGHLIGHTED": "marked"}.get(row["event_type"])
    place = f' chapter="{inert(row["chapter_title"])}"' if row["chapter_title"] else ""
    about = f'\n(about: "{inert(row["about"][:MAX_WORDS])}")' if row["about"] else ""
    words = inert(row["words"][:MAX_WORDS])
    return f'<note ref="{ref}" reader="{did or "wrote"}"{place}>\n{words}{about}\n</note>'
