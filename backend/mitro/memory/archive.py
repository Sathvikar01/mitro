"""The Journal as an archive of Markdown files that the reader can keep.

There is one folder for each book and one file for each page, with links between linked pages. The
files work without the internet: only a link to a place in a book opens Mitro. The database stays
the source, and each archive is made from what is there at that moment. The words of the reader
stand apart from the sentence of Mitro, which can be wrong.
"""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from datetime import date, datetime, tzinfo
from hashlib import sha256
from typing import Any, Literal
from urllib.parse import quote
from uuid import UUID

from mitro.db import Connection
from mitro.memory.links import EVIDENCE_IS_OPEN
from mitro.memory.recall import REACH, list_memories
from mitro.paging import PAGE

# "read": as far as the reader has read in each book. "here": only up to where they are now.
UpTo = Literal["read", "here"]

MOST_QUOTE = 300  # Characters from the book for one note. The archive is no copy of a book.
MOST_NAME = 60  # Characters of a title in the name of a folder.
RELATIONS = {"same": "Same idea", "different": "Different view"}
DID = {
    "QUESTION_ASKED": "I asked",
    "REFLECTION_RECORDED": "I wrote a reflection",
    "ANNOTATION_CREATED": "I wrote a note",
    "PASSAGE_HIGHLIGHTED": "I highlighted",
    "MEMORY_CORRECTED": "I corrected Mitro",
}
LIMITS = {
    "read": "Each book is here as far as I have read it.",
    "here": "Each book is here only up to the page where I was.",
}

# The pages of the journal in use, with the limit of the reader in the book of each page.
_PAGES = f"""
  with page as (
    select m.id, m.book_id, m.updated_at, m.event_ids,
      case when %(up_to)s = 'here' then r.current_seq
        when r.completed_at is null then r.furthest_seq end as up_to_seq
    from memories m left join reading_progress r
      on r.reader_id = m.reader_id and r.book_id = m.book_id
    where m.reader_id = %(reader)s and m.status = 'active' and m.kind <> 'preference'
      and {EVIDENCE_IS_OPEN.format(m="m")}
  ), open_page as (
    select page.* from page where page.up_to_seq is null or not exists (
      select 1 from reader_events e left join passages p on p.id = e.passage_id
      where e.event_id = any(page.event_ids)
        and {REACH.replace("%(book)s", "page.book_id")} > page.up_to_seq)
  )"""


async def preview(conn: Connection, reader_id: UUID, up_to: UpTo) -> list[dict[str, Any]]:
    """The number of pages for each book. The pages without a book have no id, and stand last."""
    return await (
        await conn.execute(
            f"{_PAGES} select b.id, b.title, b.author, b.edition_label, b.created_at,"
            " count(*) as pages from open_page o left join books b on b.id = o.book_id"
            " group by b.id order by b.id is null, lower(b.title), b.created_at, b.id",
            {"reader": reader_id, "up_to": up_to},
        )
    ).fetchall()


async def build(
    conn: Connection,
    reader_id: UUID,
    *,
    book_ids: list[UUID],
    without_book: bool,
    up_to: UpTo,
    zone: tzinfo,
    app_url: str,
) -> bytes:
    """The zip file with the pages that are there now, for the books that the reader chose."""
    params = {"reader": reader_id, "up_to": up_to, "books": book_ids, "loose": without_book}
    rows = await (
        await conn.execute(
            f"{_PAGES} select o.id, o.book_id, o.up_to_seq from open_page o"
            " where o.book_id = any(%(books)s) or (o.book_id is null and %(loose)s)"
            " order by o.updated_at, o.id",
            params,
        )
    ).fetchall()
    ids = [row["id"] for row in rows]
    pages = await _whole(conn, reader_id, rows)
    first = await _first_versions(conn, reader_id, ids)
    books = await (
        await conn.execute(
            "select id, title, author from books where id = any(%s)"
            " order by lower(title), created_at, id",
            (book_ids,),
        )
    ).fetchall()
    links = await (
        await conn.execute(
            "select one, two, relation, name from memory_links where reader_id = %s"
            " and one = any(%s) and two = any(%s) order by created_at, id",
            (reader_id, ids, ids),
        )
    ).fetchall()

    folders = {book["id"]: f"{_name(book['title'])} ({_local(book['id'])})" for book in books}
    folders[None] = "Without a book"
    where: dict[UUID, tuple[str, str]] = {}  # The path of a page, and its title.
    for page in pages:
        day = _day(page, zone)
        local = _local(first.get(page["id"], page["id"]))
        path = f"{folders[page['book_id']]}/{day.isoformat()} ({local}).md"
        where[page["id"]] = path, _long(day)
    about = {page["id"]: _plain(page["book_title"] or "Without a book") for page in pages}
    others: dict[UUID, list[str]] = {}
    for link in links:
        for one, two in ((link["one"], link["two"]), (link["two"], link["one"])):
            if one in where and two in where:
                name = link["name"] or RELATIONS[link["relation"]]
                path, title = where[two]
                line = f"- {_plain(name)}: [{title}, {about[two]}](../{quote(path)})"
                others.setdefault(one, []).append(line)

    files: dict[str, str] = {}
    groups: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    for book in [*books, {"id": None, "title": "Without a book", "author": None}]:
        kept = [page for page in pages if page["book_id"] == book["id"]]
        if not kept:
            continue
        groups.append((book, kept))
        files[f"{folders[book['id']]}/index.md"] = _book_index(book, kept, where)
        for page in kept:
            path, title = where[page["id"]]
            files[path] = _page(page, title, path, book, others.get(page["id"], []), zone, app_url)
    files["index.md"] = _index(groups, folders, len(pages), up_to, datetime.now(zone).date())
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(files, key=lambda path: (path != "index.md", path)):
            archive.writestr(f"mitro-journal/{path}", files[path])
    return out.getvalue()


async def _whole(
    conn: Connection, reader_id: UUID, rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """The whole pages, oldest first. The limit of the book also hides later words in a page."""
    groups: dict[tuple[UUID | None, int | None], list[UUID]] = {}
    for row in rows:
        groups.setdefault((row["book_id"], row["up_to_seq"]), []).append(row["id"])
    found: dict[UUID, dict[str, Any]] = {}
    for (book, up_to_seq), ids in groups.items():
        for start in range(0, len(ids), PAGE):
            some = await list_memories(
                conn,
                reader_id,
                part="pages",
                memory_ids=ids[start : start + PAGE],
                here=book,
                up_to_seq=up_to_seq if book else None,
            )
            found |= {page["id"]: page for page in some}
    # A page that another device deleted in this moment is not there.
    return [found[row["id"]] for row in rows if row["id"] in found]


async def _first_versions(conn: Connection, reader_id: UUID, ids: list[UUID]) -> dict[UUID, UUID]:
    """The oldest version of each page. A correction then keeps the name of the file."""
    rows = await (
        await conn.execute(
            "with recursive line as ("
            "  select id as page, id, supersedes_id from memories"
            "   where id = any(%(ids)s) and reader_id = %(reader)s"
            "  union all select l.page, m.id, m.supersedes_id from line l"
            "   join memories m on m.id = l.supersedes_id where m.reader_id = %(reader)s"
            ") select page, id from line where supersedes_id is null",
            {"ids": ids, "reader": reader_id},
        )
    ).fetchall()
    return {row["page"]: row["id"] for row in rows}


def _index(
    groups: list[tuple[dict[str, Any], list[dict[str, Any]]]],
    folders: dict[UUID | None, str],
    count: int,
    up_to: UpTo,
    today: date,
) -> str:
    lines = [
        "# My reading journal",
        "",
        f"Saved from Mitro on {_long(today)}: {_pages(count)}. {LIMITS[up_to]}",
        "",
        "This is a copy. A change here does not change Mitro, and a later change in Mitro is not",
        "here. The files need no internet. Only a link to a place in a book opens Mitro, and there",
        "I sign in.",
        "",
        "## Books",
        "",
    ]
    for book, kept in groups:
        by = f", {_plain(book['author'])}" if book["author"] else ""
        path = quote(f"{folders[book['id']]}/index.md")
        lines.append(f"- [{_plain(book['title'])}]({path}){by}: {_pages(len(kept))}")
    if not groups:
        lines.append("There are no pages yet.")
    return "\n".join(lines) + "\n"


def _book_index(
    book: dict[str, Any], kept: list[dict[str, Any]], where: dict[UUID, tuple[str, str]]
) -> str:
    lines = [f"# {_plain(book['title'])}", ""]
    if book["author"]:
        lines += [_plain(book["author"]), ""]
    lines += ["[All books](../index.md)", ""]
    for page in kept:
        path, title = where[page["id"]]
        said = _plain(_shorter(_own_words(page), 120))
        lines.append(f"- [{title}]({quote(path.split('/')[1])}): {said}")
    return "\n".join(lines) + "\n"


def _page(
    page: dict[str, Any],
    title: str,
    path: str,
    book: dict[str, Any],
    others: list[str],
    zone: tzinfo,
    app_url: str,
) -> str:
    local = path.rsplit("(", 1)[1].removesuffix(").md")
    lines = ["---", f'id: "{local}"', f"date: {_day(page, zone).isoformat()}"]
    if book["id"]:
        lines.append(f'book: "{_local(book["id"])}"')
    lines += [
        "---",
        "",
        f"# {title}",
        "",
        f"[{_plain(book['title'])}](index.md)",
        "",
        "## My words",
        "",
    ]
    if page["saved"]:
        lines += [_quoted(page["text"]), "", "I saved these words myself.", ""]
    quotes = set()
    for event in page["evidence"]:
        # The words that the reader saved can be a part of a longer note.
        if event["words"] and not (
            page["saved"] and _plain(event["words"]) == _plain(page["text"])
        ):
            lines += [_quoted(event["words"]), ""]
        lines += [_source(event, zone, app_url), ""]
        if event["about"] and event["about"] not in quotes:  # A note has the words of its mark.
            quotes.add(event["about"])
            about = _quoted(_shorter(event["about"], MOST_QUOTE))
            lines += ["From the book:", "", about, ""]
    if page["text"] not in [_own_words(page), *(e["words"] for e in page["evidence"])]:
        lines += ["## What Mitro understood", "", "This is a summary of Mitro. It can be wrong."]
        lines += ["", _quoted(page["text"]), ""]
    if others:
        lines += ["## Linked pages", "", *others, ""]
    return "\n".join(lines).rstrip() + "\n"


def _source(event: dict[str, Any], zone: tzinfo, app_url: str) -> str:
    """What the reader did, when, and where in the book."""
    day = _long(datetime.fromisoformat(event["created_at"]).astimezone(zone).date())
    text = f"{DID.get(event['type'], 'I wrote')}, {day}"
    place = ", ".join(_plain(x) for x in (event["book_title"], event["chapter_title"]) if x)
    if not place or not event["book_id"]:
        return text
    at = f"?at={event['seq']}" if event["seq"] else ""
    return f"{text}, [{place}]({app_url}/read/{event['book_id']}{at})"


def _own_words(page: dict[str, Any]) -> str:
    """The newest words of the reader behind a page, as the Journal shows them."""
    if page["saved"]:
        return page["text"]
    return next((e["words"] for e in reversed(page["evidence"]) if e["words"]), page["text"])


def _day(page: dict[str, Any], zone: tzinfo) -> date:
    """The day of the first words behind the page. They are in the order of their time."""
    first = page["evidence"][0]["created_at"] if page["evidence"] else None
    return (datetime.fromisoformat(first) if first else page["created_at"]).astimezone(zone).date()


def _long(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def _pages(count: int) -> str:
    return f"{count} {'page' if count == 1 else 'pages'}"


def _local(id_: UUID) -> str:
    """A short name that stays the same in each archive, and that is not an id of Mitro."""
    return sha256(id_.bytes).hexdigest()[:10]


def _name(title: str) -> str:
    """A title that can be a folder on each system. The local id behind it makes it the only one."""
    text = unicodedata.normalize("NFC", title)
    # The two joiners are a part of words in Indian scripts. Other characters without a form go.
    joiners = "\u200c\u200d"
    text = "".join(
        " " if c not in joiners and unicodedata.category(c)[0] in "CZ" else c for c in text
    )
    text = " ".join(re.sub(r'[<>:"/\\|?*]', " ", text).split()).lstrip(". ")
    if len(text) > MOST_NAME:
        text = text[: MOST_NAME + 1].rsplit(" ", 1)[0][:MOST_NAME]
    return text.rstrip(". ") or "Book"


def _shorter(text: str, most: int) -> str:
    text = text.strip()
    return text if len(text) <= most else text[: most + 1].rsplit(None, 1)[0][:most].rstrip() + "…"


def _plain(text: str) -> str:
    """One line in which no character is a sign of Markdown or HTML."""
    return re.sub(r"([\\`*_\[\]<>#|~&])", r"\\\1", " ".join(text.split()))


def _quoted(text: str) -> str:
    """A quote that keeps its lines: two spaces at the end of a line are a new line."""
    lines = [_plain(line) for line in text.strip().splitlines()]
    return "  \n".join(f"> {line}" for line in lines)
