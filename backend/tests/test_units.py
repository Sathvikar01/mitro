from __future__ import annotations

import asyncio
import re
from types import SimpleNamespace
from typing import Any

import pytest
from conftest import reply

from mitro.ai import retrieval
from mitro.ai.answers import _only_claims
from mitro.ai.prompts import LANGUAGES, PROMPT_DIR, QUERY_PROMPT, TASKS, answer_system_prompt
from mitro.ai.retrieval import is_english
from mitro.ai.routing import choose_route
from mitro.ai.sarvam import CallLog
from mitro.ai.validation import (
    InvalidAnswer,
    check_answer,
    latin_names,
    locate_quote,
    repeats_memory,
)
from mitro.memory import intent

SOURCE = (
    "“Curiouser and curiouser!” cried Alice — she was much  surprised; ‘What a tale,’ she said."
)


def test_production_prompts_have_at_most_100_lines() -> None:
    files = list(PROMPT_DIR.glob("*.md"))
    assert files
    assert all(len(f.read_text(encoding="utf-8").splitlines()) <= 100 for f in files)


@pytest.mark.parametrize("route", TASKS)
@pytest.mark.parametrize("language", LANGUAGES)
def test_prompt_is_complete_for_each_route_and_language(route: str, language: str) -> None:
    prompt = answer_system_prompt(route, language)
    assert "{" not in prompt
    assert LANGUAGES[language][0] in prompt
    assert "read only up to the last passage" in prompt


@pytest.mark.parametrize(
    ("quote", "found"),
    [
        ('"curiouser and curiouser!" cried Alice', "Curiouser and curiouser!” cried Alice"),
        ("she was much surprised", "she was much  surprised"),
        ("'What a tale,' she said", "What a tale,’ she said"),
        ("Alice was surprised", None),
        ("she", None),
        ("", None),
    ],
)
def test_quotes_resolve_to_the_exact_source_text(quote: str, found: str | None) -> None:
    result = locate_quote(quote, SOURCE)
    assert result == found
    assert result is None or result in SOURCE


def test_quote_under_the_wrong_label_is_moved_to_the_right_passage() -> None:
    sources = {"P1": "Something else entirely.", "P2": SOURCE}
    checked = check_answer(reply("Alice was amazed.", "P1 | she was much surprised"), sources, "en")
    assert [(c.ref, c.quote) for c in checked.citations] == [("P2", "she was much  surprised")]


def test_ellipsis_quote_keeps_its_longest_real_part() -> None:
    raw = reply("Alice was amazed.", "[P1] | curiouser ... she was much surprised")
    assert check_answer(raw, {"P1": SOURCE}, "en").citations[0].quote == "she was much  surprised"


def test_code_mixed_answer_passes_and_wrong_script_fails() -> None:
    mixed = reply("ಆಲಿಸ್‌ಗೆ ಆಶ್ಚರ್ಯವಾಯಿತು, daisy-chain ಮಾಡಬೇಕೆಂದು ಯೋಚಿಸಿದಳು.", "P1 | she was much surprised")
    assert check_answer(mixed, {"P1": SOURCE}, "kn").status == "answered"
    with pytest.raises(InvalidAnswer):
        check_answer(mixed, {"P1": SOURCE}, "hi")


@pytest.mark.parametrize(
    ("question", "selection", "route"),
    [
        ("Why is she angry?", True, "explain_selection"),
        ("Translate this into Hindi", True, "translate_selection"),
        ("ಇದನ್ನು ಅನುವಾದ ಮಾಡಿ", True, "translate_selection"),
        ("Who is the Queen?", False, "ask_book"),
        ("What happened at the end of the passage?", False, "ask_book"),
        ("What happens at the end of this passage?", False, "ask_book"),
        ("What happens at the end?", False, "spoiler_request"),
        ("Tell me the ending", False, "spoiler_request"),
        ("ಕಥೆ ಹೇಗೆ ಮುಗಿಯುತ್ತದೆ?", False, "spoiler_request"),
        ("आगे क्या होता है?", True, "spoiler_request"),
    ],
)
def test_routing_is_deterministic(question: str, selection: bool, route: str) -> None:
    assert choose_route(question, has_selection=selection, finished=False) == route


def test_language_and_name_detection() -> None:
    assert is_english("Who is Zoë?")
    assert is_english("Does Sandip really leave for Rangpur in the morning?")
    assert not is_english("Alice ಯಾರು?")
    for latin in (
        "Alice yaake attlu?",
        "sandip subah nikal jata hai kya",
        'Bimala "apple of her eye" artha enu?',
    ):
        assert not is_english(latin)
    assert latin_names("She met the White Rabbit and later Bill. Then Dinah slept.") == [
        "Bill",
        "Dinah",
        "White Rabbit",
    ]


# Shapes that sarvam-105b-conversations really sent on 2026-12-25.
@pytest.mark.parametrize(
    "tail",
    [
        "CITATIONS:\n<ref> | she was much surprised\nNAMES:\nEND",
        "CITATIONS:\n<ref> she was much surprised </ref>\nNAMES:\nAlice,\nEND",
        "CITATIONS:\n<4 to 20 words copied exactly> she was much surprised.\nNAMES:\nAlice END",
        "CITATIONS:\nP9 | she was much surprised\nNAMES: Alice",
        "CITATIONS:\nP1 | she was much surprised\nEND\nCITATIONS:\nP1 | none\nNAMES: Alice\nEND",
    ],
)
def test_live_reply_shapes_keep_a_real_quote(tail: str) -> None:
    checked = check_answer(
        f"STATUS: answered\nANSWER:\nAlice was amazed.\n{tail}", {"P1": SOURCE}, "en"
    )
    assert [(c.ref, c.quote) for c in checked.citations] == [("P1", "she was much  surprised")]
    assert checked.names in ([], ["Alice"])


@pytest.mark.parametrize("tail", ["END", "END\nCITATIONS:\nNAMES: Alice\nEND", "NAMES:\nEND"])
def test_a_reply_without_an_answer_needs_no_citations(tail: str) -> None:
    raw = f"STATUS: not_in_text\nANSWER: The passages do not say it.\n{tail}"
    assert check_answer(raw, {"P1": SOURCE}, "en").answer == "The passages do not say it."


@pytest.mark.parametrize("route", ["explain_selection", "translate_selection", "ask_book"])
@pytest.mark.parametrize("language", ["en", "kn", "hi"])
def test_production_prompt_is_complete_and_short(route: str, language: str) -> None:
    prompt = answer_system_prompt(route, language)
    assert not re.search(r"[{}]", prompt)
    assert len(prompt.splitlines()) <= 100
    # The reply for a translation is the translation. Every other reply is a short answer.
    assert ("nothing else)" in prompt) == (route == "translate_selection")


def test_a_copied_memory_is_found_and_words_of_the_book_are_not() -> None:
    book = "Down, down, down. Would the fall never come to an end? She had plenty of time."
    memory = ["Compares the slow fall to waiting at a bus stand at night."]
    assert repeats_memory("It is like waiting at a bus stand, slow and dark.", memory, book)
    assert not repeats_memory(
        "The slow fall gives her plenty of time to look around.", memory, book
    )
    assert not repeats_memory("She had plenty of time.", ["Notes she had plenty of time."], book)


def test_a_quote_needs_the_words_and_not_the_marks() -> None:
    source = "“Come back!” the cook said. “It’s ‘Mira’s’ lamp—not yours.”"
    assert locate_quote("Come back, the cook said, it's Mira's lamp", source) == (
        "Come back!” the cook said. “It’s ‘Mira’s’ lamp"
    )
    assert locate_quote("Come back, said the cook", source) is None
    assert locate_quote("the cook said Mira's lamp", source) is None
    assert (
        locate_quote("ಅಜ್ಜನ ಕಾಗದಗಳು ನೆನಪಾದವು", "“ಅಜ್ಜನ ಕಾಗದಗಳು, ನೆನಪಾದವು!”") == "ಅಜ್ಜನ ಕಾಗದಗಳು, ನೆನಪಾದವು"
    )


@pytest.mark.parametrize(
    ("questions", "message", "asks"),
    [
        (["What did I say about the gate?"], "", "mine"),
        (["What was the last thing I wrote?"], "", "mine"),
        (["What did my note about this say?"], "", "mine"),
        (["Which line did I choose?"], "", "mine"),
        (["What did I say about the gate?", "Who opened it?"], "", "both"),
        (["Was I right about the gate?"], "", "both"),
        (["Does the book show that he lies?"], "Does the book show it like I said?", "both"),
        (["Who opened the gate?"], "I think it is silly. Who opened the gate?", "book"),
        (['Why does she say "What did I ask you?"'], "", "book"),
        (["Did Mira say what I thought she would?"], "", "book"),
        (["What does the word I highlighted mean?"], "", "both"),
        (["What happens to the character I asked about?"], "", "both"),
        (["How is the man I mentioned related to Alice?"], "", "both"),
        (["What does the line I marked mean?"], "", "both"),
        (["What did I say about the man I mentioned?"], "", "mine"),
        (["What I said about the gate?"], "", "mine"),
        (["Which line I marked last?"], "", "mine"),
        (["What was it that I thought about the gate?"], "", "mine"),
        (["What is it I should think of the King?"], "", "book"),
        (["What is it I must have asked for, in the shop?"], "", "book"),
        (["Did I mark this line?"], "", "mine"),
        (["Remind me what I said about Nikhil."], "", "mine"),
        (["Tell me what I said about Nikhil."], "", "mine"),
        (["What do I think of Bimala?"], "", "mine"),
        (["Have I asked about the gate before?"], "", "mine"),
        (["Remind me who Bimala is."], "", "book"),
        (["Can you remind me what happened in the last chapter?"], "", "book"),
        (["How do I say this word?"], "", "book"),
        (["Why do I feel sorry for Sandip?"], "", "book"),
        (["Have I seen Amulya earlier in the book?"], "", "book"),
        (["Am I right to think that she left?"], "", "book"),
        (["Did Bimala return?"], "मैंने पढ़ा कि बिमला चली गई, क्या वह वापस आई थी?", "book"),
        (["What happened?"], "maine socha tha ki wo so rahi thi, kya hua tha?", "book"),
        (["What was said?"], "maine gate ke baare mein kya kaha tha?", "mine"),
        (["What was asked?"], "मैंने पहले कौन सा सवाल पूछा था?", "mine"),
        (["I like the Queen, who is she?"], "", "book"),
        (["I thought she slept, right?"], "", "book"),
        (["What happened to the man?"], "मैंने जिस आदमी के बारे में पूछा था उसका क्या हुआ था?", "book"),
        (["What is the gate about?"], "gate bagge naanu en andidde?", "mine"),
        (["What comment did I make on the gate?"], "", "mine"),
        (["What opinion did I give about Meera before?"], "", "mine"),
        (["What was it I said about the gate a little while ago?"], "", "mine"),
        (["What was the comment I already made about the gate, remind me."], "", "mine"),
        (["What is the remark Meera made about the gate?"], "", "book"),
        (["What was it she said about the gate?"], "", "book"),
        (["What was said about the gate?"], "gate bagge naan en helidde", "mine"),
        (["What was said about the gate?"], "गेट के बारे में मैंने क्या कहा था?", "mine"),
        (["What was the view on the ferry?"], "नाव पर मैंने क्या राय दी थी?", "mine"),
        (["What was the ferry remark?"], "नाव के बारे में मैंने क्या remark किया था?", "mine"),
        (["What happened to the ferry?"], "मैंने क्या किया था?", "book"),
    ],
)
def test_the_source_of_an_answer(questions: list[str], message: str, asks: str) -> None:
    assert intent.asks_for(questions, message) == asks


@pytest.mark.parametrize(
    ("question", "sign"),
    [
        ("What did I say about the Dodo?", True),
        ("ನಾಯಿಮರಿ ಬಗ್ಗೆ ನಾನು ಏನು ಹೇಳಿದ್ದೆ?", True),
        ("Dodo ke baare mein maine kya kaha tha?", True),
        ("caterpillar bagge naanu modlu en helidde?", True),
        ("When she burned the letter, what comment did I make?", True),
        ("What was the comment I already made about Bill?", True),
        ("Why is the Rabbit afraid?", False),
        ("ಮೊಲ ಯಾಕೆ ಹೆದರಿದೆ?", False),
        ("खरगोश क्यों डरता है?", False),
        ("I do not understand this line.", False),
        ('Why does she say "I said what I mean"?', False),
    ],
)
def test_only_a_question_with_a_sign_pays_for_the_router(question: str, sign: bool) -> None:
    assert intent.can_be_about_reader(question) is sign


def test_a_draft_before_the_status_is_not_shown() -> None:
    raw = (
        "She was tired.\n"
        + "STATUS: answered\nANSWER: She was bored.\nCITATIONS:\nP1 | Meera carried a lamp\nEND"
    )
    checked = check_answer(raw, {"P1": "Meera carried a lamp"}, "en")
    assert checked.answer == "She was bored."
    with pytest.raises(InvalidAnswer):
        check_answer("She was tired.", {"P1": "Meera carried a lamp"}, "en")


def test_the_call_that_writes_the_question_does_not_hide_a_claim_about_the_reader() -> None:
    log = CallLog()
    log.add(service="chat", prompt_version=QUERY_PROMPT, error_code=None)
    assert not _only_claims(log)
    log.add(service="chat", prompt_version="answer_v5", error_code="claim_about_reader")
    assert _only_claims(log)


def test_the_past_of_another_person_is_not_the_past_of_the_reader() -> None:
    assert intent.can_be_about_reader("naanu yenu helidde?")
    assert not intent.can_be_about_reader("nanu yenu nidde?")


def test_a_question_that_takes_too_long_to_write_is_recorded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Slow:
        settings = SimpleNamespace(chat_model="model")

        async def chat(self, *_: Any, **__: Any) -> str:
            await asyncio.sleep(5)
            return ""

    monkeypatch.setattr(retrieval, "QUERY_SECONDS", 0.01)
    log, question = CallLog(), "ದೀಪ ಯಾಕೆ?"
    assert asyncio.run(retrieval._in_english(question, Slow(), log, [])) == question  # type: ignore[arg-type]
    assert [(r["status"], r["error_code"]) for r in log.rows] == [("error", "timeout")]


@pytest.mark.parametrize(
    ("asked", "words", "same"),
    [
        ("What did I say about burning the wooden bridge?", "They burned a good bridge!", True),
        ("What did I say about the bridge?", "The bridge is a trap.", False),
        ("What did I say about Meera and Basava?", "Meera and Basava should talk.", False),
        ("What comment did I make about something?", "I would write something about that.", False),
    ],
)
def test_two_shared_words_are_the_same_thing_and_names_do_not_count(
    asked: str, words: str, same: bool
) -> None:
    assert intent._same_thing(asked, {"words": words}) is same


def test_a_refused_note_with_the_same_words_is_shown() -> None:
    rows = [
        {"event_type": "REFLECTION_RECORDED", "words": words, "about": None, "chapter_title": None}
        for words in ("They burned a good bridge for nothing.", "The ferry was late.")
    ]

    class Refuses:
        async def chat(self, *_: Any, **__: Any) -> str:
            return (
                "QUESTION: What did I say about burning the bridge?\nTHING: burning the bridge\n"
                "WHICH: all\nM1 | a waste | NO\nM2 | a ferry | NO"
            )

    judged = asyncio.run(intent.judge(Refuses(), CallLog(), "q", "", rows))  # type: ignore[arg-type]
    assert judged is not None and judged.chosen == rows[:1]


def test_the_line_of_facts_never_reaches_the_reader() -> None:
    raw = "FACTS: Meera carried the lamp. The question asks why.\n" + reply(
        "The steps were dark.", "P1 | Meera carried a brass lamp"
    )
    checked = check_answer(raw, {"P1": "Meera carried a brass lamp down the steps."}, "en")
    assert checked.answer == "The steps were dark."


@pytest.mark.parametrize(
    ("line", "good"),
    [
        ("PROOF: P1 | Meera carried a brass lamp | FULL\n", True),
        ("PROOF: P1 | Meera carried a brass lamp | PLAN\n", False),
        ("PROOF: - | - | NONE\n", False),
        ("", False),
    ],
)
def test_only_full_proof_allows_an_answer(line: str, good: bool) -> None:
    raw = line + reply("The steps were dark.", "P1 | Meera carried a brass lamp").split("\n", 1)[1]
    sources = {"P1": "Meera carried a brass lamp down the steps."}
    if good:
        assert check_answer(raw, sources, "en", proof=True).status == "answered"
    else:
        with pytest.raises(InvalidAnswer, match="PROOF"):
            check_answer(raw, sources, "en", proof=True)
    assert check_answer(raw, sources, "en").status == "answered"


@pytest.mark.parametrize("prompt", ["answer_v6", "answer_v7"])
def test_the_new_prompts_have_the_layout_and_the_limit(prompt: str) -> None:
    text = answer_system_prompt("ask_book", "kn", prompt)
    assert len(text.splitlines()) <= 100
    assert "FACTS:" in text and "where the reader stopped" in text
