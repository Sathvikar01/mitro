from __future__ import annotations

import uuid
from typing import Any

from conftest import STORY, Reader


def test_import_is_idempotent_and_logged_once(reader: Reader) -> None:
    first = reader.upload(STORY.encode())
    second = reader.upload(STORY.encode(), "other-name.txt")
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["book"]["id"] == second.json()["book"]["id"]
    book = first.json()["book"]
    assert book["title"] == "The Lamp of Hampi"
    assert book["imported"] is True
    assert book["furthest_seq"] is None


def test_a_new_title_is_the_same_edition_but_new_text_is_not(reader: Reader) -> None:
    book = reader.import_story()
    assert reader.import_story(STORY.replace("Hampi", "Gadag")) == book
    assert reader.import_story(STORY.replace("parrot", "mynah")) != book


def test_position_is_saved_and_restored(reader: Reader) -> None:
    book = reader.import_story()
    passage = reader.read_to(book, "torn letter")
    saved = reader.ok("GET", f"/books/{book}")
    assert saved["current_passage_id"] == passage["id"]
    assert saved["current_chapter_title"] == "CHAPTER TWO"
    # A new session resumes at the same place.
    session = reader.ok("POST", f"/books/{book}/sessions", json={"session_id": str(uuid.uuid4())})
    assert session["session"]["start_seq"] == passage["seq"]
    # Going back moves the place, not the boundary.
    first = reader.passages(book)[0]
    progress = reader.move(book, first["id"])
    assert (progress["current_seq"], progress["furthest_seq"]) == (1, passage["seq"])


def test_a_jump_does_not_open_unread_text(reader: Reader) -> None:
    book = reader.import_story()
    reader.open(book)
    last = reader.passages(book)[-1]
    jumped = reader.move(book, last["id"], "jump")
    assert (jumped["current_seq"], jumped["furthest_seq"]) == (last["seq"], 1)
    assert jumped["completed_at"] is None
    marked = reader.move(book, last["id"], "marked_read")
    assert marked["furthest_seq"] == last["seq"]
    assert marked["completed_at"] is not None


def test_a_very_long_read_step_counts_as_a_jump(reader: Reader) -> None:
    text = "\n\n".join(f"Paragraph number {i} of a long book about rivers." for i in range(300))
    book = reader.import_story(text)
    reader.open(book)
    passages = reader.passages(book)
    assert reader.move(book, passages[299]["id"])["furthest_seq"] == 1
    assert reader.move(book, passages[100]["id"])["furthest_seq"] == 101


def test_the_reader_can_finish_a_long_book_after_a_jump(reader: Reader) -> None:
    """The button "I have finished this book" sends `marked_read`: the reader says it."""
    text = "\n\n".join(f"Paragraph number {i} of a long book about rivers." for i in range(300))
    book = reader.import_story(text)
    reader.open(book)
    last = reader.passages(book)[-1]
    assert reader.move(book, last["id"], "jump")["furthest_seq"] == 1
    assert reader.move(book, last["id"], "marked_read")["completed_at"] is not None
    # The end, the date and the shelf stay when the book is opened again.
    reader.open(book)
    (kept,) = reader.ok("GET", "/books")
    assert (kept["current_seq"], kept["furthest_seq"]) == (last["seq"], last["seq"])
    assert kept["completed_at"] is not None


def test_repeated_position_update_is_ignored(reader: Reader, sql: Any) -> None:
    book = reader.import_story()
    reader.open(book)
    passages = reader.passages(book)
    reader.move(book, passages[2]["id"], key="same-key-1")
    reader.move(book, passages[4]["id"])
    late = reader.move(book, passages[2]["id"], key="same-key-1")
    assert late["current_seq"] == passages[4]["seq"]
    count = sql(
        "select count(*) as n from reader_events where reader_id = %s"
        " and event_type = 'READING_POSITION_UPDATED'",
        reader.id,
    )
    assert count[0]["n"] == 2


def test_sessions_close_once_and_stale_ones_end_at_last_activity(reader: Reader, sql: Any) -> None:
    book = reader.import_story()
    old = reader.open(book)
    sql(
        "update reading_sessions set started_at = now() - interval '3 hours',"
        " last_activity_at = now() - interval '2 hours' where id = %s",
        old,
    )
    new = reader.open(book)
    row = sql("select * from reading_sessions where id = %s", old)[0]
    assert row["end_reason"] == "inactive"
    assert row["ended_at"] == row["last_activity_at"]
    for _ in range(2):
        closed = reader.ok("POST", f"/sessions/{new}/end")
        assert closed["end_reason"] == "closed"
    ended = sql(
        "select payload from reader_events where reader_id = %s"
        " and event_type = 'READING_SESSION_ENDED'",
        reader.id,
    )
    assert sorted(e["payload"]["reason"] for e in ended) == ["closed", "inactive"]


def test_a_place_that_arrives_after_the_session_ended_is_kept(reader: Reader, sql: Any) -> None:
    book = reader.import_story()
    session = reader.open(book)
    reader.ok("POST", f"/sessions/{session}/end")
    passages = reader.ok("GET", f"/books/{book}/chapters/2")["passages"]
    late, unknown = passages[0], passages[1]
    for passage, sent in ((late, session), (unknown, str(uuid.uuid4()))):
        place = reader.ok(
            "PUT",
            f"/books/{book}/progress",
            json={
                "passage_id": passage["id"],
                "movement": "jump",
                "session_id": sent,
                "idempotency_key": str(uuid.uuid4()),
            },
        )
        assert place["current_seq"] == passage["seq"]
    row = sql("select * from reading_sessions where id = %s", session)[0]
    assert row["end_seq"] == late["seq"]
    assert row["last_activity_at"] <= row["ended_at"]


def test_highlight_and_note_persist_and_delete_removes_their_words(
    reader: Reader, sql: Any
) -> None:
    book = reader.import_story(STORY.replace("brass lamp", "🪔 lamp"))
    session = reader.open(book)
    passage = next(p for p in reader.passages(book) if "🪔" in p["content"])
    # Browser offsets: the lamp sign takes two UTF-16 units.
    start = len(passage["content"].split("🪔")[0].encode("utf-16-le")) // 2
    highlight_id = str(uuid.uuid4())
    body = {
        "id": highlight_id,
        "passage_id": passage["id"],
        "start_offset": start,
        "end_offset": start + 7,
        "note": "The lamp matters.",
        "session_id": session,
    }
    created = reader.ok("POST", f"/books/{book}/highlights", json=body)
    assert (created["quote"], created["note"]) == ("🪔 lamp", "The lamp matters.")
    assert reader.ok("POST", f"/books/{book}/highlights", json=body)["id"] == highlight_id
    reader.ok("PATCH", f"/highlights/{highlight_id}", json={"note": "It comes back."})
    listed = reader.ok("GET", f"/books/{book}/highlights")
    assert [(h["quote"], h["note"]) for h in listed] == [("🪔 lamp", "It comes back.")]
    events = "select event_type from reader_events where payload ->> 'highlight_id' = %s"
    types = sorted(e["event_type"] for e in sql(events, highlight_id))
    assert types == ["ANNOTATION_CREATED", "ANNOTATION_CREATED", "PASSAGE_HIGHLIGHTED"]
    reader.ok("DELETE", f"/highlights/{highlight_id}")
    assert reader.ok("GET", f"/books/{book}/highlights") == []
    assert sql(events, highlight_id) == []


def test_bad_selection_offsets_are_refused(reader: Reader) -> None:
    book = reader.import_story()
    passage = reader.passages(book)[0]
    body = {"id": str(uuid.uuid4()), "passage_id": passage["id"], "start_offset": 3}
    response = reader.request(
        "POST", f"/books/{book}/highlights", json={**body, "end_offset": 90000}
    )
    assert (response.status_code, response.json()["error"]["code"]) == (422, "bad_selection")


def test_word_search_stays_inside_the_read_part(reader: Reader) -> None:
    book = reader.import_story()
    reader.read_to(book, "torn letter")
    assert reader.ok("GET", f"/books/{book}/search?q=letter")["results"]
    assert reader.ok("GET", f"/books/{book}/search?q=ferryman")["results"] == []


def test_history_can_be_deleted_for_one_book_and_for_all(reader: Reader, sql: Any) -> None:
    kept = reader.import_story()
    removed = reader.import_story(STORY.replace("parrot", "mynah"))
    for book in (kept, removed):
        reader.read_to(book, "torn letter")
    count = "select count(*) as n from reader_events where reader_id = %s and book_id = %s"
    reader.ok("DELETE", f"/history?book_id={removed}")
    assert sql(count, reader.id, removed)[0]["n"] == 0
    assert sql(count, reader.id, kept)[0]["n"] > 0
    reader.ok("DELETE", "/history")
    left = reader.ok("GET", "/history")
    assert all(left[key] == [] for key in ("sessions", "questions", "reflections", "highlights"))
