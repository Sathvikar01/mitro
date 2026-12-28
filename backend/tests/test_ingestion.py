from __future__ import annotations

import io
import uuid
import zipfile

import pytest
from conftest import STORY
from reportlab.lib.pagesizes import A5
from reportlab.pdfgen import canvas

from mitro.ingestion import IngestionError, build_book, parse_file
from mitro.ingestion.text import MAX_PASSAGE_CHARS
from mitro.languages import LANGUAGES

CONTAINER = (
    '<?xml version="1.0"?><container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
    '<rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>'
)
OPF = """<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf"
 xmlns:dc="http://purl.org/dc/elements/1.1/"><metadata><dc:title>The Lamp</dc:title>
 <dc:creator>Test Author</dc:creator><dc:language>en-IN</dc:language>
 <dc:identifier>urn:isbn:1</dc:identifier></metadata>
 <manifest><item id="nav" href="nav.xhtml" properties="nav"/><item id="a" href="a.xhtml"/>
 <item id="b" href="b.xhtml"/></manifest>
 <spine><itemref idref="nav"/><itemref idref="a"/><itemref idref="b"/></spine></package>"""
NAV = """<html xmlns:epub="http://www.idpf.org/2007/ops"><body><nav epub:type="toc"><ol>
 <li><a href="a.xhtml">One</a></li><li><a href="a.xhtml#two">Two</a></li>
 <li><a href="b.xhtml">Three</a></li></ol></nav></body></html>"""
PAGE_A = """<html><head><title>x</title><script>steal()</script></head><body>
 <h2>One</h2><p>Meera carried
 a <i>brass</i> lamp.</p><h2><a id="two"/>Two</h2>
 <p class="poem">The lamp is old<br/>the night is long</p></body></html>"""
PAGE_B = """<html><body><h2>Three</h2>
 <div>Loose text <b>in a div</b>.<p>And a paragraph.</p></div></body></html>"""


def epub(**changes: str) -> bytes:
    files = {
        "META-INF/container.xml": CONTAINER,
        "OEBPS/content.opf": OPF,
        "OEBPS/nav.xhtml": NAV,
        "OEBPS/a.xhtml": PAGE_A,
        "OEBPS/b.xhtml": PAGE_B,
        **changes,
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def build(data: bytes, name: str, owner: uuid.UUID | None = None):
    parsed, file_format = parse_file(data, name)
    return build_book(parsed, file_format, data, owner_id=owner)


def code_of(data: bytes, name: str) -> str:
    with pytest.raises(IngestionError) as caught:
        build(data, name)
    return caught.value.code


def test_epub_chapters_passages_and_locations() -> None:
    built = build(epub(), "lamp.epub")
    assert (built.book["title"], built.book["author"]) == ("The Lamp", "Test Author")
    assert built.book["language"] == "en"
    assert [c["title"] for c in built.chapters] == ["One", "Two", "Three"]
    texts = [(p["kind"], p["content"]) for p in built.passages]
    assert texts == [
        ("heading", "One"),
        ("text", "Meera carried a brass lamp."),
        ("heading", "Two"),
        ("verse", "The lamp is old\nthe night is long"),
        ("heading", "Three"),
        ("text", "Loose text in a div."),
        ("text", "And a paragraph."),
    ]
    assert '"href": "OEBPS/a.xhtml"' in built.passages[1]["source_location"]
    assert [p["seq"] for p in built.passages] == list(range(1, 8))


def test_plain_text_keeps_every_word_and_line_numbers() -> None:
    built = build(STORY.encode(), "story.txt")
    assert [c["title"] for c in built.chapters] == ["CHAPTER ONE", "CHAPTER TWO", "CHAPTER THREE"]
    source_words = STORY.split("\n\n", 1)[1].split()
    assert " ".join(p["content"] for p in built.passages).split() == source_words
    assert built.passages[0]["source_location"] == '{"line_start": 5, "line_end": 5}'


def test_the_language_line_of_a_text_file_gives_our_code() -> None:
    for code, spec in LANGUAGES.items():
        raw = f"Title: A Lamp\nLanguage: {spec.name}\n\n" + STORY.split("\n\n", 1)[1]
        assert build(raw.encode(), "lamp.txt").book["language"] == code


def test_pdf_text_with_page_locations_and_without_page_numbers() -> None:
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=A5)
    page.setTitle("Lamp PDF")
    for number in range(1, 5):
        y = 540
        lines = ["CHAPTER I" if number == 1 else "CHAPTER II"] if number in (1, 3) else []
        lines += [f"Page {number} line {i} tells how Meera carried the lamp up." for i in range(9)]
        for line in lines:
            page.drawString(40, y, line)
            y -= 16
        page.drawString(200, 30, str(number))
        page.showPage()
    page.save()
    built = build(buffer.getvalue(), "lamp.pdf")
    assert built.book["title"] == "Lamp PDF"
    assert [c["title"] for c in built.chapters] == ["CHAPTER I", "CHAPTER II"]
    body = " ".join(p["content"] for p in built.passages)
    assert "Page 4 line 8" in body
    assert not body.rstrip().endswith(" 4")
    assert '"page": 3' in built.chapters[1]["source_location"]


def test_ids_are_stable_and_edition_is_separate_from_owner() -> None:
    one, two = uuid.uuid4(), uuid.uuid4()
    first, again, other = (build(STORY.encode(), "a.txt", o) for o in (one, one, two))
    assert [p["id"] for p in first.passages] == [p["id"] for p in again.passages]
    assert first.book["id"] != other.book["id"]
    assert first.book["edition_hash"] == other.book["edition_hash"]
    assert [p["stable_key"] for p in first.passages] == [p["stable_key"] for p in other.passages]
    changed = build(STORY.replace("brass", "copper").encode(), "a.txt", one)
    assert changed.book["edition_hash"] != first.book["edition_hash"]


def test_long_paragraph_is_split_without_losing_text() -> None:
    paragraph = 'She said "wait." ' + "The river was wide and the boat was slow. " * 120
    built = build(paragraph.encode(), "long.txt")
    assert len(built.passages) > 1
    assert max(len(p["content"]) for p in built.passages) <= MAX_PASSAGE_CHARS
    assert " ".join(p["content"] for p in built.passages) == paragraph.strip()
    assert '"part": 2' in built.passages[1]["source_location"]


def test_gutenberg_boilerplate_is_not_book_text() -> None:
    data = (
        "Title: Alice\nAuthor: Lewis Carroll\n\n"
        "*** START OF THE PROJECT GUTENBERG EBOOK ALICE ***\n\nAlice sat by her sister.\n\n"
        "*** END OF THE PROJECT GUTENBERG EBOOK ALICE ***\n\nLicence terms."
    )
    built = build(data.encode(), "pg.txt")
    assert [p["content"] for p in built.passages] == ["Alice sat by her sister."]


@pytest.mark.parametrize(
    ("data", "name", "code"),
    [
        (b"", "empty.txt", "empty"),
        (b"PK\x03\x04broken", "x.epub", "bad_epub"),
        (b"%PDF-1.4 broken", "x.pdf", "bad_pdf"),
        (b"plain words", "x.epub", "wrong_type"),
        (b"\x00\x01\x02binary", "x.txt", "not_text"),
        (b"   \n\n  ", "blank.txt", "no_text"),
    ],
)
def test_bad_files_are_refused(data: bytes, name: str, code: str) -> None:
    assert code_of(data, name) == code


def test_scanned_pdf_is_refused() -> None:
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer)
    page.rect(10, 10, 100, 100)
    page.showPage()
    page.save()
    assert code_of(buffer.getvalue(), "scan.pdf") == "no_text_layer"


def test_drm_zip_bomb_and_xml_entities_are_refused() -> None:
    drm = '<encryption><EncryptionMethod Algorithm="http://ns.adobe.com/adept"/></encryption>'
    assert code_of(epub(**{"META-INF/encryption.xml": drm}), "x.epub") == "drm_protected"
    assert code_of(epub(**{"OEBPS/bomb.bin": "0" * (81 * 1024 * 1024)}), "x.epub") == "too_large"
    entity = '<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>'
    evil = CONTAINER.replace('<?xml version="1.0"?>', f'<?xml version="1.0"?>{entity}')
    assert code_of(epub(**{"META-INF/container.xml": evil}), "x.epub") == "bad_epub"
