"""A sentence about the reader is saved only when it says what the reader said."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from conftest import FakeSarvam, Reader
from test_memory import (
    PROMISE,
    block,
    catch_up,
    memories,
    prefer,
    read_session,
    reasons,
    texts,
)

from mitro.memory import gate


@pytest.fixture
def book(reader: Reader) -> str:
    return reader.import_story()


def test_the_opposite_of_the_words_is_not_saved(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [block("Sees the lamp as a warning.")]
    sarvam.meaning = "D1 | sees a promise | sees a warning | the opposite | CHANGED"
    read_session(reader, book, PROMISE)
    assert texts(reader) == []
    assert reasons(sql, reader) == ["changed_meaning"]
    # The whole words of the reader go to the check, with the reader as the subject.
    assert f"<words>{PROMISE}</words>" in sarvam.meanings[0]
    assert "<sentence>The reader sees the lamp as a warning.</sentence>" in sarvam.meanings[0]
    # The words themselves stay, and the run does not read them again.
    assert PROMISE in reader.request("GET", "/history").text
    assert catch_up(reader)["outcome"] == "idle"


def test_only_the_fair_sentences_of_a_run_are_saved(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [
        "\n".join(
            block(text, events=ref, quote=quote).removesuffix("\nEND")
            for text, ref, quote in (
                ("Sees the lamp as a promise.", "E1", "The lamp feels like a promise"),
                ("Finds the brother wonderful.", "E2", "what a wonderful brother"),
                ("Thinks that the street is empty.", "E3", "The street is so empty"),
            )
        )
    ]
    # Two verdicts for one sentence are not a yes.
    lines = ["D1 | a | a | - | FAIR", "D2 | a | a | b | UNCLEAR", "D3 | a | a | b | CHANGED"]
    sarvam.meaning = "\n".join([*lines, "D3 | a | a | b | FAIR"])
    read_session(reader, book, PROMISE, "Oh, what a wonderful brother.", "The street is so empty.")
    assert texts(reader) == ["Sees the lamp as a promise."]
    assert reasons(sql, reader) == ["unclear_meaning", "unclear_meaning"]


def test_nothing_is_saved_without_the_check(reader: Reader, sarvam: FakeSarvam, book: str) -> None:
    sarvam.chat = [block()]
    sarvam.meaning = httpx.Response(400, json={})
    read_session(reader, book, PROMISE)
    assert texts(reader) == []
    sarvam.chat, sarvam.meaning = [block()], None
    assert catch_up(reader)["accepted"] == 1  # The words were not marked as read.


def test_a_reply_without_all_verdicts_is_no_judgement(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    sarvam.chat = [block()]
    sarvam.meaning = "D1 | says FAIR | but the line has no end"
    read_session(reader, book, PROMISE)
    assert texts(reader) == []
    assert len(sarvam.meanings) == 2  # It was asked one more time.
    sarvam.chat, sarvam.meaning = [block()], None
    assert catch_up(reader)["accepted"] == 1


def test_the_exact_words_of_a_wish_need_no_check(reader: Reader, sarvam: FakeSarvam) -> None:
    sarvam.chat = ["NONE"]
    prefer(reader, "Short answers, please.")
    catch_up(reader)
    assert texts(reader) == ["Short answers, please."]
    assert sarvam.meanings == []


@pytest.mark.parametrize(
    ("text", "question", "fair"),
    [
        ("Thinks that the captain hates the boy.", "Why is the captain so cruel?", False),
        ("Asked why the captain is so cruel.", "Why is the captain so cruel?", True),
        ("Is unsure why the captain is cruel.", "Why is the captain so cruel?", True),
        ("Wonders if she lied.", "ಅವಳು ಸುಳ್ಳು ಹೇಳಿದಳಾ?", True),
        ("Thinks that she lied.", "ಅವಳು ಸುಳ್ಳು ಹೇಳಿದಳಾ?", False),
        ("Thinks that she lied.", "I think she lied, am I right?", True),
        ("Thinks that he is afraid.", "मुझे लगता है वह डरा हुआ है, सही?", True),
        ("Thinks that he lied.", "ಅವನು ಸುಳ್ಳು ಹೇಳಿದ ಅಂತ ನನಗೆ ಅನಿಸುತ್ತೆ, ಸರಿನಾ?", True),
        # The view of a character is not the view of the reader.
        ("Thinks that he lied.", "ಅವನು ಸುಳ್ಳು ಹೇಳಿದ ಅಂತ ಅವಳಿಗೆ ಯಾಕೆ ಅನಿಸುತ್ತೆ?", False),
        ("Thinks that he lied.", "उसे क्यों लगता है कि वह झूठा है?", False),
    ],
)
def test_a_question_is_not_a_belief(text: str, question: str, fair: bool) -> None:
    if fair:
        gate.check_asked(text, [question])
    else:
        with pytest.raises(gate.Rejected, match="question_as_belief"):
            gate.check_asked(text, [question])


LATER = "The lamp still keeps its word to me."
SAME = block("Finds that the lamp keeps its word.", action="SAME M1", quote=LATER.strip("."))


@pytest.fixture
def remembered(reader: Reader, sarvam: FakeSarvam, book: str) -> dict[str, Any]:
    sarvam.chat = [block()]
    read_session(reader, book, PROMISE)
    return memories(reader)[0]


def test_a_repeated_thought_is_one_more_source(
    reader: Reader, sarvam: FakeSarvam, book: str, remembered: dict[str, Any]
) -> None:
    sarvam.chat = [SAME]
    read_session(reader, book, LATER)
    (one,) = memories(reader, None)
    assert (one["id"], one["text"]) == (remembered["id"], remembered["text"])
    assert [e["words"] for e in one["evidence"]] == [PROMISE, LATER]
    # The new words are compared with the sentence of the memory, two times.
    assert len(sarvam.meanings) == 3
    assert all("<sentence>The reader sees the lamp as a promise." in m for m in sarvam.meanings)
    assert sarvam.meanings[2].count(LATER) == 1
    # And the new sentence must follow from the older one.
    assert "<sentence>The reader finds that the lamp keeps its word." in sarvam.meanings[2]
    catch_up(reader)
    assert len(memories(reader)[0]["evidence"]) == 2  # Nothing is counted again.


def test_a_new_version_that_says_nothing_new_is_one_more_source(
    reader: Reader, sarvam: FakeSarvam, book: str, remembered: dict[str, Any]
) -> None:
    sarvam.chat = [
        block("Thinks the lamp keeps a promise.", action="UPDATE M1", quote=LATER.strip("."))
    ]
    sarvam.meaning = "D1 | a | a | nothing | FAIR\nD2 | a | a | nothing | FAIR"
    read_session(reader, book, LATER)
    (one,) = memories(reader, None)
    assert (one["id"], len(one["evidence"])) == (remembered["id"], 2)


@pytest.mark.usefixtures("remembered")
@pytest.mark.parametrize("action", ["UPDATE", "SAME"])
def test_a_thought_that_adds_something_is_not_only_a_source(
    reader: Reader, sarvam: FakeSarvam, book: str, action: str
) -> None:
    words = "The lamp is still a promise, but one that she will break."
    new = "Sees the lamp as a promise that she will break."
    sarvam.chat = [block(new, action=f"{action} M1", quote=words)]
    yes = "D1 | a | a | - | FAIR\nD2 | a | a | - | FAIR"
    adds = "D1 | a | a | - | FAIR\nD2 | a | a | breaks it | CHANGED"
    replies = iter([yes, adds])
    sarvam.meaning = lambda _: next(replies)
    read_session(reader, book, words)
    older = [] if action == "UPDATE" else ["Sees the lamp as a promise."]
    assert sorted(texts(reader)) == sorted([*older, new])


@pytest.mark.usefixtures("remembered")
def test_a_refused_link_does_not_come_back_by_its_words(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    words = "Now the lamp is a plain threat."
    sarvam.chat = [block("Sees the lamp as a promise.", action="SAME M1", quote=words)]
    sarvam.meaning = "D1 | a threat | a promise | b | CHANGED\nD2 | a | a | - | FAIR"
    read_session(reader, book, words)
    assert [len(m["evidence"]) for m in memories(reader)] == [1]
    assert reasons(sql, reader) == ["duplicate"]


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("ಅವನು ಬರಲ್ಲ.", True),
        ("ಅವನು ಬರಲಾರ.", True),
        ("ಅವಳಿಗೆ ಅದು ಬೇಡ", True),
        ("ಇಲ್ಲಿ ದೀಪ ಇದೆ.", False),
        ("ಎಲ್ಲಾ ಚೆನ್ನಾಗಿದೆ.", False),
        ("ಎಲ್ಲ ಚೆನ್ನಾಗಿದೆ, ಅವನು ಬರಬಲ್ಲ.", False),
        ("वह बुरा नहीं।", True),
        ("दीपक, न कि चिट्ठी", True),
        ("उसका मतलब साफ है।", False),
    ],
)
def test_a_not_is_seen_in_each_language(text: str, said: bool) -> None:
    assert bool(gate._SAYS_NOT.search(text)) == said


@pytest.mark.usefixtures("remembered")
def test_a_reversal_is_never_a_source(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    # Only one of the two has a "not", so this needs no model. It is a thought of its own.
    words = "The lamp keeps no promise at all."
    sarvam.chat = [block("Sees no promise in the lamp.", action="SAME M1", quote=words)]
    read_session(reader, book, words)
    assert {m["text"]: len(m["evidence"]) for m in memories(reader)} == {
        "Sees the lamp as a promise.": 1,
        "Sees no promise in the lamp.": 1,
    }
    assert len(sarvam.meanings) == 2
    # Without a "not", the check sees it. Then the new version stands in place of the older one.
    words = "Now the lamp is a plain threat."
    sarvam.chat = [block("Sees the lamp as a threat.", action="UPDATE M2", quote=words)]
    sarvam.meaning = "D1 | a threat | a promise | opposite | CHANGED\nD2 | a | a | nothing | FAIR"
    read_session(reader, book, words)
    assert sorted(texts(reader)) == ["Sees no promise in the lamp.", "Sees the lamp as a threat."]
    assert reasons(sql, reader) == []


@pytest.mark.usefixtures("remembered")
def test_a_question_does_not_support_a_belief(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = ["STATUS: not_in_text\nANSWER:\nThe passages do not say it.\nEND"]
    reader.ask(book, "Is the lamp a promise to her?", answer_language="en")
    quote = "Is the lamp a promise to her"
    sarvam.chat = [block("Asked if the lamp is a promise.", action="SAME M1", quote=quote)]
    catch_up(reader)
    assert [len(m["evidence"]) for m in memories(reader)] == [1, 1]
    assert reasons(sql, reader) == []


@pytest.mark.usefixtures("remembered")
def test_a_new_view_replaces_only_the_memory_that_it_is_about(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [block("Finds the street too quiet.", quote="The street is too quiet")]
    read_session(reader, book, "The street is too quiet.")
    words = "Now the lamp is a plain threat."
    both = [block("Sees the lamp as a threat.", action=f"UPDATE M{i}", quote=words) for i in (1, 2)]
    sarvam.chat = ["\n".join(both).replace("\nEND", "", 1)]
    read_session(reader, book, words)
    assert sorted(texts(reader)) == ["Finds the street too quiet.", "Sees the lamp as a threat."]
    assert reasons(sql, reader) == ["duplicate"]


@pytest.mark.usefixtures("remembered")
@pytest.mark.parametrize("refused", [False, True])
def test_the_words_of_a_new_view_take_nothing_else_away(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any, refused: bool
) -> None:
    words = "The street is too quiet."
    text = "Is depressed about the street." if refused else "Finds the street too quiet."
    new = block(text, quote=words).removesuffix("END")
    sarvam.chat = [new + block(action="RETRACT M1", quote=words)]
    read_session(reader, book, words)
    assert sorted(texts(reader)) == [text, "Sees the lamp as a promise."][refused:]
    assert ("forbidden_inference" in reasons(sql, reader)) == refused
    assert "not_taken_back" in reasons(sql, reader)
