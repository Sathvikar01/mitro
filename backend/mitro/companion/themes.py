"""The human situations that Mitro can look for in two books.

Near vectors and shared words both found passages that only look alike: two keys, two cakes, two
moods. So a link starts from a situation. A cue finds a sentence that may show it. The model then
answers one question about one passage, and never sees the other one or hears that a link is
wanted. The two answers decide what is said, and the words that are shown come from this file.

The cues are plain English, so a book in another language gives no link.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    name: str
    shared: str  # "Both passages are about ..."
    # What the passage shows: answer 1 or answer 2. Each one ends "In <book>, ...".
    sides: tuple[str, str]
    # Letters that every cue holds. They rule out most passages fast, also in the database.
    letters: str
    cues: tuple[str, ...]


THEMES = (
    Theme(
        "identity",
        "being sure or unsure of who you are",
        ("someone is unsure who they are", "someone is sure who they are"),
        "am i|i am|are you|self|really am|truly am",
        (
            r"\bwho (in the world |on earth )?(am I|I am|are you)\b(?!,? (that|to)\b)",
            r"\bwhat I (really|truly) am\b",
            r"\bnot (be |been |feel )?(myself|quite myself)\b",
            r"\bmy (true|real|own) self\b",
            r"\b(know|knew|understand|understood) (myself|himself|herself)\b",
        ),
    ),
    Theme(
        "orders",
        "being told what to do",
        ("someone does as they are told", "someone refuses to do as they are told"),
        "obey|refuse|do it| go|ordered|told|bid",
        (
            r"\bdared? not (disobey|refuse)\b",
            r"\bdisobey(ed)?\b",
            r"\bobey(ed)? (me|you|him|her|them|my|his|your|orders)\b",
            r"\b(I|we) (won.t|will not|shall not|shan.t) (obey|do it|go|be ordered)\b",
            r"\bdo(ing)? as (I was|he was|she was|I am|you are) (told|bid|bidden)\b",
        ),
    ),
    Theme(
        "fairness",
        "a rule or a judgement that may be unfair",
        ("someone accepts it", "someone says that it is wrong"),
        "fair|just",
        (
            r"\bunfair(ly)?\b",
            r"\bunjust(ly)?\b",
            r"\binjustice\b",
            r"\bnot (at all )?(fair|just)\b",
        ),
    ),
    Theme(
        "alone",
        "being alone",
        ("someone suffers from being alone", "someone wants to be alone"),
        "lonel|alone|to talk to|to speak to|to turn to",
        (
            r"\b(lonely|loneliness)\b",
            r"\b(all|quite|so|utterly) alone\b",
            r"\b(nobody|no one|none) to (talk|speak|turn) to\b",
            r"\b(leave|left|let) me alone\b",
        ),
    ),
    Theme(
        "home",
        "leaving home or longing for it",
        ("someone wants to be back home", "someone wants to get away from home"),
        "home",
        (
            r"\bhomesick\b",
            r"\b(want|wants|wanted|wish|wished|long|longed) to (go|be|get|return) (back )?home\b",
            r"\bnever (come|go|went|return|returned) (back )?home\b",
            r"\b(leave|left|leaving) (my |his |her )?home (for ever|forever|and|to)\b",
            r"\bno home\b",
        ),
    ),
    Theme(
        "regret",
        "looking back at one's own act",
        ("someone regrets what they did", "someone does not regret what they did"),
        "wish|if only|regret|remorse|repent|ought|should",
        (
            r"\bI (almost |do |often )?wish(ed)? I (had not|hadn.t|had never)\b",
            r"\b(he|she) wished (he|she) had (not|never)\b",
            r"\bif only I had\b",
            r"\bregret(s|ted)? (that|having|what|my|his|her|it)\b",
            r"\b(remorse|repented|repent of)\b",
            r"\bI (ought|should) (never|not) (to )?have\b",
        ),
    ),
    Theme(
        "shame",
        "shame",
        ("someone is ashamed", "someone refuses to be ashamed"),
        "shame",
        (
            r"\b(am|was|were|felt|feel|been) (so |quite |thoroughly |not |almost |half )?ashamed\b",
            r"\b(my|his|her) (own )?shame\b",
            r"\b(with|for|of) (very |deep )?shame\b",
        ),
    ),
    Theme(
        "pride",
        "pride in oneself",
        ("someone is proud of themselves", "the pride of someone is hurt"),
        "proud|pride|vanity",
        (
            r"\b(am|was|were|felt|feel|be) (so |very |rather |quite |too )?proud (of|to|that)\b",
            r"\b(my|his|her) (own )?(pride|vanity)\b",
        ),
    ),
    Theme(
        "fear",
        "fear",
        ("fear stops someone", "someone acts in spite of fear"),
        "frighten|afraid|scared|terrified|dare|courage",
        (
            r"\b(too|so) (much )?(frightened|afraid|scared|terrified) (to|that)\b",
            r"\b(I|he|she) dared? not\b",
            r"\b(had|have|has) not the courage\b",
            r"\b(took|plucked up|gathered|summoned) (up )?(all )?(my |his |her )?courage\b",
            r"\bnot (at all )?(afraid|frightened) (of|to)\b",
        ),
    ),
    Theme(
        "truth",
        "telling the truth",
        ("someone hides the truth or lies", "someone tells a truth that is hard to say"),
        "truth| lie|deceiv|confess",
        (
            r"\b(tell|told|telling|speak|spoke) (me |him |her |them |you )?the truth\b",
            r"\b(told|tell|telling) (me |him |her |them |you )?(a lie|lies)\b",
            r"\b(I|he|she|have|had|has) lied\b",
            r"\bdeceiv(ed|ing) (me|him|her|them|you|myself|himself|herself)\b",
            r"\b(must|to|I|he|she) confess(ed)? (that|to|it|my|his|her)\b",
        ),
    ),
    Theme(
        "growing",
        "growing up or becoming someone else",
        ("someone is glad of the change", "someone is uneasy about the change"),
        "changed|the same|different|no longer|grow up",
        (
            r"\b(I|you|he|she)( (am|are|is|was|have|had|has)|.m|.ve) (been )?"
            r"(so |quite |very )?(much )?changed\b",
            r"\bnot the same (person|man|woman|girl|boy|creature)\b",
            r"\ba different (person|creature|woman|man|girl|boy)\b",
            r"\bno longer a (child|girl|boy)\b",
            r"\bwhen I grow up\b",
        ),
    ),
    Theme(
        "wanting",
        "wanting something one should perhaps not have",
        ("someone gives in to the wish", "someone holds the wish back"),
        "resist|tempt",
        (
            r"\b(could|can) ?(not|n.t) resist\b",
            r"\btempt(ed|ation|ations)\b",
        ),
    ),
    Theme(
        "trust",
        "trusting another person",
        ("someone trusts another person", "someone doubts or betrays that trust"),
        "trust|betray|faith in",
        (
            r"\btrust(ed|ing)? (me|him|her|you|them|no one|nobody|my|his)\b",
            r"\bbetray(ed|ing)? (me|him|her|you|them|my|his|us|the trust)\b",
            r"\b(lost|lose|no|every|full|have) faith in\b",
            r"\bdistrust\w*\b",
        ),
    ),
    Theme(
        "words",
        "what words really mean",
        ("the words do not reach the other person", "someone finds the right meaning"),
        "understand| mean|words",
        (
            r"\b(don.t|do not|didn.t|did not|couldn.t|could not|can.t|cannot) (quite |at all )?"
            r"understand (you|me|him|her|what you|what he|what she|a word)\b",
            r"\bsay what (you|I) mean\b",
            r"\bmean what (you|I) say\b",
            r"\b(mere|empty|only|idle) words\b",
        ),
    ),
    Theme(
        "freedom",
        "being free or held",
        ("someone feels held or shut in", "someone feels free"),
        "freedom|liberty|bondage|captiv| free|prison|slave| cage",
        (
            r"\b(freedom|liberty|bondage|captivity)\b",
            r"\b(set|am|was|is|be) free\b(?! (from|of|to))",
            r"\b(am|was|like|be) a (prisoner|captive|slave)\b",
            r"\b(my|this|a|the) (cage|prison)\b",
        ),
    ),
    Theme(
        "learning",
        "what lessons are worth",
        ("someone finds the learning useful", "someone finds the learning useless"),
        "taught|teach|learn|education|of lessons|of books",
        (
            r"\b(taught|teach|teaches) (me|him|her|us|them|you) (nothing|that|how|to|the)\b",
            r"\b(learn|learned|learnt) (nothing|my lesson|that)\b",
            r"\b(use|good) of (learning|lessons|teaching|books|education)\b",
            r"\b(my|his|her|your) education\b",
        ),
    ),
    Theme(
        "dream",
        "not knowing what is real",
        ("someone cannot tell what is real", "someone sees again what is real"),
        "dream| mind|senses|wits|reason| mad|whether",
        (
            r"\b(only|all|been|was it|is it) a dream\b",
            r"\b(out of|lost|losing) (my|his|her|your) (mind|senses|wits|reason)\b",
            r"\b(am|was) I (mad|dreaming)\b",
            r"\b(I|he|she) (must be |am |was |were )?(going |gone |quite )mad\b",
            r"\bwhether (I|he|she|it) (was|were|had) (a dream|dreaming|awake|dreamt|real)\b",
        ),
    ),
    Theme(
        "power",
        "power over other people",
        ("someone uses power over others", "someone resists the power of another"),
        "power over|tyran|despot|bull|force",
        (
            r"\bpower over (me|him|her|you|them|us|others|people|men|women)\b",
            r"\b(tyrant|tyranny|tyrannical|despot|bully|bullied|bullying)\b",
            r"\bby (sheer )?force\b",
        ),
    ),
    Theme(
        "mercy",
        "how the weak are treated",
        ("someone shows mercy", "someone shows no mercy"),
        "mercy|pity|merciless|pitiless|cruel|forg",
        (
            r"\b(have|had|show|showed|shown|no|without) (some |any |no )?(mercy|pity)\b",
            r"\b(merciless|pitiless)\b",
            r"\bcruel(ty)? (to|of|towards)\b",
            r"\bforg(ive|ave|iven) (me|him|her|you|them|myself|himself|herself)\b",
        ),
    ),
    Theme(
        "others",
        "what other people think",
        (
            "someone minds what other people think",
            "someone does not mind what other people think",
        ),
        "people|they|everybody|the world|laugh|others",
        (
            r"\bwhat (will|would|might) (people|they|the world|everybody|others) (say|think)\b",
            r"\b(people|they|everybody|the world) (will|would|may|might) (say|think|laugh)\b",
            r"\blaugh(ed|ing)? at (me|him|her|us)\b",
            r"\bwhat (people|others|the world) (say|think|thinks|says)\b",
        ),
    ),
    Theme(
        "too late",
        "time that is lost",
        ("someone feels that it is too late", "someone feels that there is still time"),
        "too late|wast",
        (
            r"\b(is|was|be|now|all) too late\b",
            r"\btoo late (to|for|now)\b",
            r"\bwast(ed|ing) (my|his|her|your|the) (time|life|years)\b",
        ),
    ),
)

BY_NAME = {theme.name: theme for theme in THEMES}
_CUES = {t.name: re.compile("|".join(f"(?:{cue})" for cue in t.cues), re.I) for t in THEMES}
ANY_LETTERS = "|".join(theme.letters for theme in THEMES)

# A sentence ends at . ! or ? but not after "Mr." or an initial.
_SENTENCE = re.compile(
    r".+?(?<!\bMr)(?<!\bMrs)(?<!\bDr)(?<!\bSt)(?<!\b[A-Z])[.!?]+[”’\"')\]_]*(?=\s|$)", re.DOTALL
)
_START = re.compile(r"[“‘\"'(_]*[A-Z]")
SHORTEST, LONGEST = 40, 260  # Characters of a quote.


def sentences_with(text: str) -> dict[str, str]:
    """For each theme, the first whole sentence of the passage with a cue, exactly as printed."""
    found: dict[str, str] = {}
    low = text.lower()
    cues = {
        theme.name: _CUES[theme.name]
        for theme in THEMES
        if any(some in low for some in theme.letters.split("|"))
    }
    for part in _SENTENCE.finditer(text):
        sentence = part[0].strip()
        if SHORTEST <= len(sentence) <= LONGEST and _START.match(sentence):
            for name, cue in cues.items():
                if name not in found and cue.search(sentence):
                    found[name] = sentence
    return found


def weight(quote: str) -> int:
    """How much a sentence can say alone: somebody speaks of themselves, and it is not tiny."""
    return bool(re.search(r"\b(I|my|me|myself)\b", quote)) + (len(quote) >= 70)


def opening(theme: Theme) -> str:
    return f"Both passages are about {theme.shared}"


def in_words(theme: Theme, title_a: str, side_a: int, title_b: str, side_b: int) -> str:
    """What Mitro says about a link. Every word is from this file, except the two titles."""
    title_a, title_b = (
        title if len(title) <= 80 else title[:79].rstrip() + "…" for title in (title_a, title_b)
    )
    if side_a == side_b:
        return f"{opening(theme)}. In both, {theme.sides[side_a - 1]}."
    return (
        f"{opening(theme)}, but they differ. In {title_a},"
        f" {theme.sides[side_a - 1]}. In {title_b}, {theme.sides[side_b - 1]}."
    )
