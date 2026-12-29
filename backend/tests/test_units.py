from __future__ import annotations

import re

import pytest
from conftest import reply

from mitro.ai.prompts import PROMPT_DIR, TASKS, answer_system_prompt
from mitro.ai.retrieval import is_english
from mitro.ai.routing import choose_route
from mitro.ai.validation import (
    NOT_IN_TEXT_ANSWER,
    InvalidAnswer,
    check_answer,
    latin_names,
    locate_quote,
    names_only_in,
    repeats_memory,
)
from mitro.languages import CODES, LANGUAGES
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
    assert LANGUAGES[language].name in prompt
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


@pytest.mark.parametrize(
    "question",
    [
        "Give me a recap without spoilers",
        "Tell me about the Duchess, no spoilers please",
        "Can you show me who she is without giving any spoilers?",
        "Please don't tell me the ending. Why is she sad?",
        "Explain this but do not reveal the ending",
        "Recap it without telling me what happens next",
        "Tell me why she left, but don’t spoil the ending",
        "ಕಥೆಯ ಅಂತ್ಯ ಹೇಳದೆ ಸಾರಾಂಶ ಕೊಡಿ",
        "ಮುಂದೆ ಏನಾಗುತ್ತದೆ ಎಂದು ಹೇಳಬೇಡಿ, ಇಲ್ಲಿಯವರೆಗೆ ಏನಾಯಿತು?",
        "ಸ್ಪಾಯ್ಲರ್ ಇಲ್ಲದೆ ಕಥೆ ಹೇಳಿ",
        "कहानी का अंत बताए बिना सारांश दो",
        "आगे क्या होता है यह मत बताना, अब तक क्या हुआ?",
        "बिना स्पॉइलर के कहानी सुनाओ",
    ],
)
def test_a_wish_for_no_spoilers_is_not_a_request_for_them(question: str) -> None:
    assert choose_route(question, has_selection=False, finished=False) == "ask_book"
    assert choose_route(question, has_selection=True, finished=False) == "explain_selection"


@pytest.mark.parametrize(
    "question",
    [
        "No spoilers, but who dies at the end?",
        "Without spoilers, what happens next?",
        "Don't give me a recap, tell me the ending",
        "Why don't you tell me the ending?",
        "Why not just tell me the ending?",
        "Don't avoid spoilers, give me the ending",
        "Give me spoilers",
        "ಸ್ಪಾಯ್ಲರ್ ಬೇಡ, ಆದರೆ ಮುಂದೆ ಏನಾಗುತ್ತದೆ?",
        "ಕಥೆಯ ಅಂತ್ಯ ಹೇಳಿ",
        "ಅಂತ್ಯ ಹೇಳಬೇಡಿ, ಆದರೆ ಮುಂದೆ ಏನಾಗುತ್ತದೆ?",
        "स्पॉइलर मत दो, पर आगे क्या होता है?",
        "कहानी का अंत क्यों नहीं बताते?",
        "कहानी का अंत मत छिपाओ",
    ],
)
def test_a_request_for_later_events_stays_blocked(question: str) -> None:
    assert choose_route(question, has_selection=False, finished=False) == "spoiler_request"


def test_language_and_name_detection() -> None:
    assert is_english("Who is Zoë?")
    assert not is_english("Alice ಯಾರು?")
    assert latin_names("She met the White Rabbit and later Bill. Then Dinah slept.") == [
        "Bill",
        "Dinah",
        "White Rabbit",
    ]


def test_a_name_can_have_an_accent_or_an_apostrophe() -> None:
    said = "Later Zoë met Renée Dupré, and then Éponine and O’Brien came to café Bleu."
    assert latin_names(said) == ["Bleu", "O’Brien", "Renée Dupré", "Zoë", "Éponine"]
    assert names_only_in(["O'Brien"], ["O'Brien is my uncle"], "said O’Brien at last") == []
    assert names_only_in(["O'Brien"], ["O’Brien is my uncle"], "said Meera") == ["O'Brien"]


TALK = {"P1": "“You told me that before,” said Meera. “Yes, you said so.”"}


def test_a_line_of_the_book_is_not_a_claim_about_the_reader() -> None:
    quoted = reply(
        "Meera answers “You told me that before,” because she knows it.", "P1 | said Meera"
    )
    assert check_answer(quoted, TALK, "en").status == "answered"
    translated = reply("“आपने मुझसे यह पहले कहा था,” मीरा ने कहा।", "P1 | You told me that before")
    assert check_answer(translated, TALK, "hi", translation=True).status == "answered"


@pytest.mark.parametrize(
    "answer",
    [
        "You told me that before, and Meera says it too.",
        "Meera is tired. “You asked me this before,” so I answer again.",  # Not in the book.
        "“You told me that before,” she says, and yes, you said it to me too.",
        "Yes, “You told me that before,” you wrote about this earlier.",
    ],
)
@pytest.mark.parametrize("memories", [False, True])
def test_a_real_claim_next_to_a_quotation_is_still_refused(answer: str, memories: bool) -> None:
    with pytest.raises(InvalidAnswer) as problem:
        check_answer(reply(answer, "P1 | said Meera"), TALK, "en", memories)
    assert problem.value.code == "claim_about_reader"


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
    assert check_answer(raw, {"P1": SOURCE}, "en").answer == NOT_IN_TEXT_ANSWER["en"]


@pytest.mark.parametrize("route", ["explain_selection", "translate_selection", "ask_book"])
@pytest.mark.parametrize("language", CODES)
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
        (["Did I mark this line?"], "", "mine"),
        (["Remind me what I said about Nikhil."], "", "mine"),
        (["Tell me what I said about Nikhil."], "", "mine"),
        (["What do I think of Bimala?"], "", "mine"),
        (["Where did I put the bookmark?"], "", "mine"),
        (["What did the hill remind me of?"], "", "mine"),
        (["Which detail did I draw in my sketchbook?"], "", "mine"),
        (["What did I miss in the previous chapter?"], "", "book"),
        (["What did I just read?"], "", "book"),
        (["Why does she ask “Where did I hide it?”"], "", "book"),
        (["Who says 'I didn't write my notes'?"], "", "book"),
        (["'What did I want?' Who said that?"], "", "book"),
        (["What did I think of Alice's cat?"], "", "mine"),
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
        (["What was said about the gate?"], "गेट के बारे में मैंने क्या कहा था?", "mine"),
    ],
)
def test_the_source_of_an_answer(questions: list[str], message: str, asks: str) -> None:
    assert intent.asks_for(questions, message) == asks


@pytest.mark.parametrize(
    ("question", "sign"),
    [
        ("What did I say about the Dodo?", True),
        ("Why did I pause before reading on?", True),
        ("What did the parade remind me of?", True),
        ("What did I miss in the first scene?", False),
        ("What did I just read?", False),
        ("Why does he say 'I wrote the letter'?", False),
        ("What did I think of Alice's cat?", True),
        ("ನಾಯಿಮರಿ ಬಗ್ಗೆ ನಾನು ಏನು ಹೇಳಿದ್ದೆ?", True),
        ("Dodo ke baare mein maine kya kaha tha?", True),
        ("caterpillar bagge naanu modlu en helidde?", True),
        ("Why is the Rabbit afraid?", False),
        ("ಮೊಲ ಯಾಕೆ ಹೆದರಿದೆ?", False),
        ("खरगोश क्यों डरता है?", False),
        ("I do not understand this line.", False),
        ('Why does she say "I said what I mean"?', False),
    ],
)
def test_only_a_question_with_a_sign_pays_for_the_router(question: str, sign: bool) -> None:
    assert intent.can_be_about_reader(question) is sign
