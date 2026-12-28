"""The Journal as Markdown files: what is in the archive, what is not, and links that work alone."""

from __future__ import annotations

import io
import posixpath
import re
import zipfile
from collections.abc import Callable
from typing import Any
from urllib.parse import unquote

import pytest
from conftest import STORY, FakeSarvam, Reader
from test_links import OTHER_EDITION, connect
from test_memory import SUPPORT, block, correct, memories, say
from test_pins import wish
from test_saved_words import keep, note

THOUGHT = "The lamp feels like a promise."
KANNADA = "ಈ ದೀಪ ನನ್ನ ಅಜ್ಜಿಯನ್ನು ನೆನಪಿಸುತ್ತದೆ."
LINK = re.compile(r"(?<!\\)\]\(([^)]+)\)")


@pytest.fixture
def book(reader: Reader) -> str:
    book = reader.import_story()
    reader.read_to(book, "brass lamp")
    return book


def preview(reader: Reader, up_to: str = "read") -> dict[str | None, int]:
    found = reader.ok("GET", "/memories/archive", params={"up_to": up_to})
    return {book["id"]: book["pages"] for book in found}


def archive(reader: Reader, *books: str, **more: Any) -> dict[str, str]:
    body = {"book_ids": list(books), "without_book": True, **more}
    response = reader.request("POST", "/memories/archive", json=body)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["cache-control"] == "private, no-store"
    with zipfile.ZipFile(io.BytesIO(response.content)) as made:
        assert made.testzip() is None
        return {name: made.read(name).decode() for name in made.namelist()}


def pages(files: dict[str, str]) -> dict[str, str]:
    return {name: text for name, text in files.items() if not name.endswith("index.md")}


def reached(files: dict[str, str]) -> set[str]:
    """The files that a reader without the internet comes to from the first one."""
    seen: set[str] = set()
    waiting = ["mitro-journal/index.md"]
    while waiting:
        name = waiting.pop()
        if name in seen:
            continue
        seen.add(name)
        for target in LINK.findall(files[name]):
            if not target.startswith("https://"):
                path = posixpath.normpath(posixpath.join(posixpath.dirname(name), unquote(target)))
                assert path in files, f"{name} leads to {path}, which is not there"
                waiting.append(path)
    return seen


def test_the_words_of_the_reader_stand_apart_from_the_summary(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    say(reader, THOUGHT, None, book)
    sarvam.chat = [block("Sees the lamp as a promise.", quote=THOUGHT)]
    assert reader.ok("POST", "/memories/consolidation")["accepted"] == 1
    kept = keep(reader, highlight_id=note(reader, book, KANNADA)).json()["id"]
    wish(reader, sarvam, "Answer in short sentences.")
    assert preview(reader) == {book: 2}

    files = archive(reader, book)
    assert len(pages(files)) == 2 and reached(files) == set(files)
    [learned] = [text for text in files.values() if "What Mitro understood" in text]
    own, summary = learned.split("## What Mitro understood")
    assert f"> {THOUGHT}" in own and "> Sees the lamp as a promise." in summary
    assert "Sees the lamp" not in own
    [saved] = [text for text in pages(files).values() if KANNADA in text]
    assert "What Mitro understood" not in saved
    # The place is a link to the book, with a short quote.
    assert re.search(
        rf"\[The Lamp of Hampi, CHAPTER ONE\]\(https://[^)]+/read/{book}\?at=2\)", saved
    )
    assert "> Meera" in saved
    whole = "\n".join([*files, *files.values()])
    assert "short sentences" not in whole  # A wish about the answers is no page.
    assert "evening power cut" not in whole
    ids = [str(reader.id), kept, *(e["event_id"] for m in memories(reader) for e in m["evidence"])]
    assert not [id_ for id_ in ids if id_ in whole]


def test_every_page_is_there_also_after_the_first_hundred(reader: Reader, book: str) -> None:
    for number in range(103):
        keep(reader, event_id=say(reader, f"Thought number {number} about it.", None, book))
    assert preview(reader) == {book: 103}
    files = archive(reader, book)
    whole = "\n".join(pages(files).values())
    assert len(pages(files)) == 103
    assert all(f"Thought number {number} about it." in whole for number in range(103))
    assert "103 pages" in files["mitro-journal/index.md"]


def test_links_work_with_equal_titles_and_names_in_every_script(reader: Reader, sql: Any) -> None:
    title = "ದೀಪ: ಹಂಪಿ / “CON” <b>[x](https://bad.example)</b>?"
    books = [
        reader.import_story(text.replace("The Lamp of Hampi", title))
        for text in (STORY, OTHER_EDITION)
    ]
    made = []
    for book in books:
        reader.read_to(book, "brass lamp")
        made.append(keep(reader, highlight_id=note(reader, book, KANNADA)).json()["id"])
    connect(reader, *made, "own", "[ಅಜ್ಜಿ](https://bad.example)")
    files = archive(reader, *books)
    assert reached(files) == set(files) and len(pages(files)) == 2
    folders = {name.split("/")[1] for name in pages(files)}
    assert len(folders) == 2
    for name in files:
        assert not re.search(r'[<>:"\\|?*]', name)
        assert all(part == part.strip(" .") for part in name.split("/"))
    assert all("ದೀಪ" in folder for folder in folders)
    for text in files.values():
        assert not [t for t in LINK.findall(text) if t.startswith("https://bad")]
    assert all("## Linked pages" in text for text in pages(files).values())

    # A link to a page that is not in the archive is left out.
    one = archive(reader, books[0])
    assert reached(one) == set(one) and len(pages(one)) == 1
    assert "Linked pages" not in "".join(one.values())

    # Another title changes the name of the folder. The names behind it stay the same.
    sql("update books set title = 'The Lamp' where id = %s", books[0])
    later = archive(reader, *books)
    assert reached(later) == set(later)
    local = lambda files: {re.findall(r"\((\w{10})\)", name)[-1] for name in pages(files)}  # noqa: E731
    assert local(later) == local(files)


def test_a_correction_keeps_the_name_and_removes_the_old_words(reader: Reader, book: str) -> None:
    kept = keep(reader, event_id=say(reader, THOUGHT, None, book)).json()["id"]
    [before] = pages(archive(reader, book))
    correct(reader, kept, "The lamp is only a lamp.")
    [(after, text)] = pages(archive(reader, book)).items()
    assert after == before
    assert "only a lamp" in text and THOUGHT not in text


def test_the_archive_has_only_what_is_there_now_and_only_of_this_reader(
    reader: Reader, book: str, new_reader: Callable[[], Reader]
) -> None:
    stay, leave, gone = (
        keep(reader, event_id=say(reader, f"{THOUGHT} {word}", None, book)).json()["id"]
        for word in ("Apricot", "Basil", "Cumin")
    )
    say(reader, "Dill waits for the next run.", None, book)
    assert preview(reader) == {book: 3}
    reader.ok("POST", f"/memories/{leave}/retraction")
    reader.ok("DELETE", f"/memories/{gone}")
    whole = "\n".join(archive(reader, book).values())
    assert "Apricot" in whole
    assert not [word for word in ("Basil", "Cumin", "Dill") if word in whole]
    assert "1 page." in whole
    stranger = new_reader()
    assert preview(stranger) == {}
    empty = archive(stranger, book)
    assert set(empty) == {"mitro-journal/index.md"}
    assert "There are no pages yet." in empty["mitro-journal/index.md"]
    assert "Hampi" not in empty["mitro-journal/index.md"]
    reader.ok("DELETE", f"/memories/{stay}")
    assert preview(reader) == {} and pages(archive(reader, book)) == {}


def test_the_archive_follows_the_limit_that_the_reader_chose(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    say(reader, "I read best at night.")
    sarvam.chat = [block("Reads best at night.", quote="I read best at night.")]
    assert reader.ok("POST", "/memories/consolidation")["accepted"] == 1
    early = keep(reader, event_id=say(reader, THOUGHT, None, book)).json()["id"]
    reader.read_to(book, "twenty years at sea")
    keep(reader, highlight_id=note(reader, book, "He is her grandfather."))  # On the first page.
    more = say(reader, "The lamp waited for the grandfather.", None, book)
    sql(SUPPORT, early, more, reader.id)
    sql(
        "update reading_progress set current_seq = 2, current_passage_id = (select id from passages"
        " where book_id = reading_progress.book_id and seq = 2) where book_id = %s",
        book,
    )
    assert preview(reader) == {book: 2, None: 1}
    assert preview(reader, "here") == {book: 1, None: 1}
    whole = "\n".join(archive(reader, book).values())
    assert "He is her grandfather." in whole and "waited for the grandfather" in whole
    here = archive(reader, book, up_to="here")
    assert len(pages(here)) == 2 and reached(here) == set(here)
    assert "grandfather" not in "\n".join(here.values())
    assert "only up to the page where I was" in here["mitro-journal/index.md"]
    [only] = pages(archive(reader, book, up_to="here", without_book=False)).values()
    assert THOUGHT in only
    assert reader.request("GET", "/memories/archive?up_to=all").status_code == 422
