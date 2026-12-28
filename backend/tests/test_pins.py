"""A pinned wish goes into every answer. Only the reader pins it, moves it or unpins it."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from conftest import FakeSarvam, Reader
from test_memory import block, catch_up, correct, memories, prefer, read_session, reasons, texts
from test_memory_answers import DARK, ask
from test_wishes import tell, wishes

from mitro.memory.writer import MAX_PIN_CHARS, MAX_PINS

ONE = "Explain with one example."
OTHERS = [
    "Answer in two short sentences.",
    "Use simple words when you explain the lamp.",
    "Give the meaning of a hard word about the temple.",
    "Always tell me who carried the lamp.",
]


@pytest.fixture
def book(reader: Reader) -> str:
    book = reader.import_story()
    reader.read_to(book, "brass lamp")
    return book


def pins(reader: Reader) -> list[str]:
    """The pinned wishes as every device sees them, first one first."""
    pinned = [m for m in memories(reader) if m["pin"]]
    return [m["id"] for m in sorted(pinned, key=lambda m: m["pin"])]


def pin(reader: Reader, *ids: str, before: list[str] | None = None) -> Any:
    seen = pins(reader) if before is None else before
    return reader.request(
        "PUT", "/memories/pins", json={"memory_ids": list(ids), "before": list(seen)}
    )


def wish(reader: Reader, sarvam: FakeSarvam, words: str, book: str | None = None) -> str:
    tell(reader, sarvam, words, "book" if book else None, book)
    return next(m["id"] for m in memories(reader) if m["text"] == words)


def test_a_pinned_wish_stays_when_others_compete(
    reader: Reader, sarvam: FakeSarvam, book: str, shared_book: str
) -> None:
    reader.read_to(shared_book, "brass lamp")
    first = wish(reader, sarvam, ONE)
    for words in OTHERS:
        wish(reader, sarvam, words)
    assert ONE not in wishes(reader, sarvam, book)  # The others are closer to the question.
    assert pin(reader, first).status_code == 204
    for id_ in (book, shared_book):
        shown = wishes(reader, sarvam, id_)
        assert shown[0] == ONE and len(shown) == 4  # The usual three keep their places.
    pin(reader)
    assert ONE not in wishes(reader, sarvam, book)


def test_the_reader_chooses_the_order_and_a_narrower_wish_still_goes_first(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    a, b = wish(reader, sarvam, ONE), wish(reader, sarvam, OTHERS[0])
    here = wish(reader, sarvam, OTHERS[1], book)
    pin(reader, a, b)
    assert wishes(reader, sarvam, book) == [OTHERS[1], ONE, OTHERS[0]]
    pin(reader, b, a, here)
    assert pins(reader) == [b, a, here]
    assert wishes(reader, sarvam, book) == [OTHERS[1], OTHERS[0], ONE]


def test_a_conflict_with_the_space_is_refused_and_changes_nothing(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    long = [(words * 20)[:290].strip() for words in ("ಉದಾಹರಣೆಯೊಂದಿಗೆ ವಿವರಿಸಿ ", "उदाहरण देकर समझाइए ")]
    assert len("".join(long).encode()) > MAX_PIN_CHARS
    ids = [wish(reader, sarvam, words) for words in long]
    assert pin(reader, *ids).status_code == 204  # The space counts letters and not bytes.
    one = wish(reader, sarvam, "x" * 5 + " short answers " + "y" * (MAX_PIN_CHARS // 4))
    refused = pin(reader, *ids, one)
    assert (refused.status_code, refused.json()["error"]["code"]) == (422, "pin_budget")
    assert pins(reader) == ids
    pin(reader)
    small = [wish(reader, sarvam, words) for words in OTHERS]
    assert len(small) == MAX_PINS + 1
    assert pin(reader, *small).json()["error"]["code"] == "pin_budget"


def test_an_edit_keeps_the_pin_and_must_fit(reader: Reader, sarvam: FakeSarvam, book: str) -> None:
    a, b = wish(reader, sarvam, ONE), wish(reader, sarvam, "Short answers. " + "a" * 280)
    pin(reader, a, b)
    new = correct(reader, a, "Explain with two examples.").json()["id"]
    assert pins(reader) == [new, b]
    too_long = correct(reader, new, "Explain. " + "b" * 390)
    assert too_long.json()["error"]["code"] == "pin_budget"
    assert pins(reader) == [new, b] and "Explain with two examples." in texts(reader)

    here = wish(reader, sarvam, OTHERS[2], book)
    pin(reader, new, b, here)
    wide = reader.ok("POST", f"/memories/{here}/every-book")["id"]
    assert pins(reader) == [new, b, wide]


def test_another_device_deletes_a_pinned_wish(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    a, b = wish(reader, sarvam, ONE), wish(reader, sarvam, OTHERS[0])
    pin(reader, a, b)
    reader.ok("DELETE", f"/memories/{a}?in_use=true")  # On the phone.
    late = pin(reader, b, a, before=[a, b])  # On the laptop, with an old page.
    assert (late.status_code, late.json()["error"]["code"]) == (409, "pins_changed")
    assert pins(reader) == [b]
    assert wishes(reader, sarvam, book) == [OTHERS[0]]


def test_stop_using_and_undo_keep_the_place(reader: Reader, sarvam: FakeSarvam, book: str) -> None:
    a, b = wish(reader, sarvam, ONE), wish(reader, sarvam, OTHERS[0])
    pin(reader, a, b)
    reader.ok("POST", f"/memories/{a}/retraction")
    assert pins(reader) == [b] and wishes(reader, sarvam, book) == [OTHERS[0]]
    reader.ok("POST", f"/memories/{a}/restoration")
    assert pins(reader) == [a, b]


def test_no_run_pins_changes_or_takes_back_a_pinned_wish(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    found = "I prefer answers with one example."
    sarvam.chat = [block(found, kind="preference", quote=found)]
    read_session(reader, book, found)
    assert pins(reader) == []  # Mitro found it, so it waits for the reader.
    [inferred] = memories(reader)
    pin(reader, inferred["id"])

    now = "I prefer answers without any example."
    sarvam.chat = [block(now, action="UPDATE M1", kind="preference", quote=now)]
    read_session(reader, book, now)
    assert set(texts(reader)) == {found, now} and pins(reader) == [inferred["id"]]
    stop = "I do not want one example any more."
    sarvam.chat = [block(action="RETRACT M1", quote=stop)]
    read_session(reader, book, stop)
    assert pins(reader) == [inferred["id"]]
    typed = "No examples please."
    prefer(reader, typed)
    sarvam.chat = [block(typed, action="UPDATE M1", kind="preference", quote=typed)]
    catch_up(reader)
    assert pins(reader) == [inferred["id"]] and typed in texts(reader)


def test_a_pin_does_not_pass_the_other_limits(
    reader: Reader, new_reader: Any, sarvam: FakeSarvam, book: str
) -> None:
    prefer(reader, "hi", "answer_language")
    sarvam.chat = []
    catch_up(reader)
    [language] = memories(reader)
    assert pin(reader, language["id"]).json()["error"]["code"] == "not_a_wish"
    a = wish(reader, sarvam, ONE)
    assert pin(reader, a, a).status_code == 409
    assert pin(reader, str(uuid.uuid4())).status_code == 409
    other = new_reader()
    assert pin(other, a).status_code == 409 and pins(reader) == []

    pin(reader, a)
    sarvam.chat = [DARK]
    session = str(uuid.uuid4())
    body = {"session_id": session, "without_memory": True}
    reader.ok("POST", f"/books/{book}/sessions", json=body)
    ask(reader, book, session_id=session)
    assert "<wish>" not in sarvam.prompts[-1]  # The reader reads without memory.


def test_a_pinned_wish_from_later_in_the_book_waits_for_its_page(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    a = wish(reader, sarvam, ONE, book)
    pin(reader, a)
    late = next(p for p in reader.passages(book) if "torn letter" in p["content"])
    sql("alter table reader_events disable trigger user")
    sql(
        "update reader_events set passage_id = %s where reader_id = %s"
        " and event_type = 'PREFERENCE_STATED'",
        late["id"],
        reader.id,
    )
    sql("alter table reader_events enable trigger user")
    sarvam.chat = [DARK]
    ask(reader, book)
    assert "<wish>" not in sarvam.prompts[-1]


def test_reasons_name_a_pinned_wish(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    said = "I prefer short answers."
    a = wish(reader, sarvam, said)
    pin(reader, a)
    stop = "I take back my wish for short answers."
    sarvam.chat = [block(action="RETRACT M1", quote=stop)]
    read_session(reader, book, stop)
    assert reasons(sql, reader) == ["pinned"]
