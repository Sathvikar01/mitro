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
    cues: tuple[str, ...]


THEMES = (
    Theme(
        "identity",
        "being sure or unsure of who you are",
        ("someone is unsure who they are", "someone is sure who they are"),
        (
            r"\bwho (in the world |on earth )?(am I|I am|I was|she was|he was)\b",
            r"\bwhat I (really|truly) am\b",
            r"\bnot (be )?(myself|himself|herself)\b",
            r"\b(my|his|her) (true|real|own) self\b",
            r"\b(know|knew|recogni[sz]ed?|understand|understood) (myself|himself|herself)\b",
        ),
    ),
    Theme(
        "orders",
        "being told what to do",
        ("someone does as they are told", "someone refuses to do as they are told"),
        (
            r"\b(dared?|daring) (not |to )?(disobey|refuse)\b",
            r"\b(dis)?obey(ed|ing|s)?\b",
            r"\bobedien(t|ce)\b",
            r"\b(I|we) (won.t|shan.t|will not|shall not)[,.!;]",
            r"\border(ed|ing|s)? (me|us|him|her|them|people) (to|about|out|off)\b",
        ),
    ),
    Theme(
        "fairness",
        "a rule or a judgement that may be unfair",
        ("someone accepts it", "someone says that it is wrong"),
        (
            r"\b(un)?(fair|just)ly\b",
            r"\bunfair\b",
            r"\b(in|un)just(ice)?\b",
            r"\bnot (at all )?(fair|just|right)\b",
            r"\bthe rules?\b",
            r"\ba rule\b",
        ),
    ),
    Theme(
        "alone",
        "being alone",
        ("someone suffers from being alone", "someone wants to be alone"),
        (
            r"\b(lonely|loneliness|solitude|solitary)\b",
            r"\b(all|quite|so|utterly|left|being) alone\b",
            r"\b(nobody|no one|none) to (talk|speak|turn) to\b",
        ),
    ),
    Theme(
        "home",
        "leaving home or longing for it",
        ("someone wants to be back home", "someone wants to get away from home"),
        (
            r"\b(back|return(ed)?|safe) (at )?home\b",
            r"\bhomesick\b",
            r"\b(leave|left|leaving|away from) (my |his |her |the |our )?(home|house)\b",
            r"\bat home\b.{0,40}\b(never|always|pleasant|happy|quiet)\b",
        ),
    ),
    Theme(
        "regret",
        "looking back at one's own act",
        ("someone regrets what they did", "someone does not regret what they did"),
        (
            r"\bwish(ed)? (I|he|she|we) (had|hadn.t|had never)\b",
            r"\bif only (I|he|she|we)\b",
            r"\b(regret(s|ted)?|remorse|repent(ed|ance)?)\b",
            r"\b(ought|should) (not |never )?(to )?have (said|done|told|gone|come|been)\b",
        ),
    ),
    Theme(
        "shame",
        "shame",
        ("someone is ashamed", "someone refuses to be ashamed"),
        (
            r"\b(ashamed|shameful|shameless)\b",
            r"\b(my|his|her|with|of|the) shame\b",
            r"\bhumiliat\w+\b",
        ),
    ),
    Theme(
        "pride",
        "pride in oneself",
        ("someone is proud of themselves", "the pride of someone is hurt"),
        (
            r"\bproud(ly)?\b",
            r"\b(my|his|her|our) (own )?(pride|vanity|conceit)\b",
            r"\bshow(ing)? off\b",
            r"\b(offended|affronted)\b",
        ),
    ),
    Theme(
        "fear",
        "fear",
        ("fear stops someone", "someone acts in spite of fear"),
        (
            r"\b(too|so|more) (frightened|afraid|scared|terrified)\b",
            r"\bdared? not\b",
            r"\b(courage|bravely|coward\w*)\b",
            r"\bnot (be )?(afraid|frightened)\b",
        ),
    ),
    Theme(
        "truth",
        "telling the truth",
        ("someone hides the truth or lies", "someone tells a truth that is hard to say"),
        (
            r"\b(told|tell|telling) (me |him |her |them |you )?(a |the )?(truth|lies?)\b",
            r"\b(deceiv\w+|deceit|deception)\b",
            r"\bconfess(ed|ion|ing)?\b",
            r"\bpretend(ed|ing|s)? (that|to|not)\b",
        ),
    ),
    Theme(
        "growing",
        "growing up or becoming someone else",
        ("someone is glad of the change", "someone is uneasy about the change"),
        (
            r"\bgrow(n|ing)? up\b",
            r"\b(when|since) I was (a (child|girl|boy)|young|little)\b",
            r"\b(have|had|has|been|be|so|how|quite) changed\b",
            r"\bnot the same\b",
            r"\bdifferent (person|creature|woman|man)\b",
        ),
    ),
    Theme(
        "wanting",
        "wanting something one should perhaps not have",
        ("someone gives in to the wish", "someone holds the wish back"),
        (
            r"\b(could|can) ?(not|n.t) (help|resist|stop (my|him|her)self)\b",
            r"\btempt(ed|ing|ation|ations)\b",
            r"\b(greed|greedy|greedily)\b",
        ),
    ),
    Theme(
        "trust",
        "trusting another person",
        ("someone trusts another person", "someone doubts or betrays that trust"),
        (
            r"\b(dis)?trust(ed|ing|s)?\b",
            r"\bbetray(ed|al|ing|s)?\b",
            r"\bfaith in (me|him|her|you|them)\b",
        ),
    ),
    Theme(
        "words",
        "what words really mean",
        ("the words do not reach the other person", "someone finds the right meaning"),
        (
            r"\b(don.t|do not|didn.t|did not|couldn.t|could not) (quite |at all )?understand"
            r" (you|me|him|her|what|a word)\b",
            r"\bmeaning (of|in) (it|that|this|the|my|his|her|your)\b",
            r"\bsay what (you|I) mean\b",
            r"\bmean what (you|I) say\b",
            r"\b(mere|empty|only|many) words\b",
        ),
    ),
    Theme(
        "freedom",
        "being free or held",
        ("someone feels held or shut in", "someone feels free"),
        (
            r"\b(freedom|liberty|bondage|captive|captivity)\b",
            r"\b(set|be|been|am|is|was) free\b",
            r"\b(prison(er)?s?|imprison\w+|shackles|chains|cage)\b",
        ),
    ),
    Theme(
        "learning",
        "what lessons are worth",
        ("someone finds the learning useful", "someone finds the learning useless"),
        (
            r"\b(my|his|her|our|the|your) lessons\b",
            r"\b(taught|teach) (me|him|her|us|them|you)\b",
            r"\b(school|education|schoolmaster|tutor)\b",
        ),
    ),
    Theme(
        "dream",
        "not knowing what is real",
        ("someone cannot tell what is real", "someone sees again what is real"),
        (
            r"\b(only|all|like|in|was|were) (a |my )?(dream|dreaming|illusion)\b",
            r"\b(out of|lost|losing) (my|his|her|your) (mind|senses|wits)\b",
            r"\b(I|he|she|you|we).{0,6} (must be |all |quite |gone )?mad\b",
        ),
    ),
    Theme(
        "power",
        "power over other people",
        ("someone uses power over others", "someone resists the power of another"),
        (
            r"\b(power|authority|mastery) (over|of (command|the strong))\b",
            r"\b(tyran\w+|despot\w*|bully\w*|bullied)\b",
            r"\bby force\b",
        ),
    ),
    Theme(
        "mercy",
        "how the weak are treated",
        ("someone shows mercy", "someone shows no mercy"),
        (
            r"\b(mercy|merciful|merciless|pitiless)\b",
            r"\b(pity (on|for|him|her|them)|pitied|pitying)\b",
            r"\bcruel(ty|ly)?\b",
            r"\bforg(ive|ave|iven|iveness)\b",
        ),
    ),
    Theme(
        "others",
        "what other people think",
        (
            "someone minds what other people think",
            "someone does not mind what other people think",
        ),
        (
            r"\b(people|they|everybody|the world) (will|would|may|might) (say|think|laugh)\b",
            r"\blaugh(ed|ing)? at (me|him|her|us|you)\b",
            r"\bwhat (people|others|they|the world) (say|think|thinks|says)\b",
        ),
    ),
    Theme(
        "too late",
        "time that is lost",
        ("someone feels that it is too late", "someone feels that there is still time"),
        (
            r"\btoo late\b",
            r"\b(wast(e|ed|ing)|los(e|t|ing)) (the |my |his |her |your )?time\b",
            r"\bnever come (back|again)\b",
        ),
    ),
)

BY_NAME = {theme.name: theme for theme in THEMES}
_CUES = {t.name: re.compile("|".join(f"(?:{cue})" for cue in t.cues), re.I) for t in THEMES}
# The same cues for the database, which writes a word edge as \y.
ANY_CUE = "|".join(f"(?:{cue})" for t in THEMES for cue in t.cues).replace(r"\b", r"\y")

_SENTENCE = re.compile(r".+?(?:[.!?]+[”’\"')\]]*(?=\s|$)|$)", re.DOTALL)
SHORTEST, LONGEST = 30, 320  # Characters of a quote.


def sentences_with(text: str) -> dict[str, str]:
    """For each theme, the first whole sentence of the passage with a cue, exactly as printed."""
    found: dict[str, str] = {}
    for part in _SENTENCE.finditer(text):
        sentence = part[0].strip()
        if SHORTEST <= len(sentence) <= LONGEST:
            for name, cue in _CUES.items():
                if name not in found and cue.search(sentence):
                    found[name] = sentence
    return found


def in_words(theme: Theme, title_a: str, side_a: int, title_b: str, side_b: int) -> str:
    """What Mitro says about a link. Every word is from this file, except the two titles."""
    if side_a == side_b:
        return f"Both passages are about {theme.shared}. In both, {theme.sides[side_a - 1]}."
    return (
        f"Both passages are about {theme.shared}, but they differ. In {title_a},"
        f" {theme.sides[side_a - 1]}. In {title_b}, {theme.sides[side_b - 1]}."
    )
