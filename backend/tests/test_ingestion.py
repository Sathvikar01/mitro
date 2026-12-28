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


def pdf(pages: list[list[str]]) -> bytes:
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=A5)
    for lines in pages:
        for row, line in enumerate(lines):
            page.drawString(40, 540 - 16 * row, line)
        page.showPage()
    page.save()
    return buffer.getvalue()


def pdf_page(number: int) -> list[str]:
    """Its first and last lines have words that no other page has."""
    own = chr(ord("a") + number) * 4
    return [f"The {own} night was long, and lamp {i} was on the {own} wall." for i in range(8)]


def test_pdf_with_short_chapters_keeps_its_numbered_headings() -> None:
    pages = [
        [f"Chapter {n // 2 + 1}", *pdf_page(n)] if n % 2 == 0 else pdf_page(n) for n in range(20)
    ]
    built = build(pdf(pages), "short.pdf")
    assert [c["title"] for c in built.chapters] == [f"Chapter {n}" for n in range(1, 11)]


@pytest.mark.parametrize("line", ["Chapter {chapter}", "Chapter {chapter} | {page}"])
def test_pdf_running_chapter_header_opens_each_chapter_only_once(line: str) -> None:
    pages = [
        [line.format(chapter=n // 5 + 1, page=n + 1), *pdf_page(n), str(n + 1)] for n in range(20)
    ]
    built = build(pdf(pages), "running.pdf")
    assert len(built.chapters) == 4
    assert [p["kind"] for p in built.passages].count("heading") == 4
    assert " ".join(p["content"] for p in built.passages).count("Chapter") == 4


def test_pdf_header_with_one_number_is_not_a_chapter() -> None:
    pages = [["Book 1 of the Lamp", *pdf_page(n)] for n in range(20)]
    built = build(pdf(pages), "series.pdf")
    assert [c["title"] for c in built.chapters] == ["Pages 1 to 15", "Pages 16 to 20"]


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


CROCODILE = """\
<p>“I’m sure those are not the right words,” said poor Alice, and her eyes
filled with tears again as she went on, “I must be Mabel after all, and
I shall have to go and live in that poky little house, and have next to
no toys to play with, and oh! ever so many lessons to learn!”</p>
<p>“How doth the little crocodile
Improve his shining tail,
And pour the waters of the Nile
On every golden scale!</p>
<p>“How cheerfully he seems to grin,
How neatly spread his claws,
And welcome little fishes in
With gently smiling jaws!”</p>
<p>Alice looked all round the table, but there was nothing on it but tea.
“I don’t see any wine,” she remarked.</p>"""


def test_the_lines_of_a_stanza_stay_and_wrapped_prose_flows() -> None:
    def book(body: str):
        return build(epub(**{"OEBPS/b.xhtml": f"<html><body>{body}</body></html>"}), "a.epub")

    built = book(CROCODILE)
    kinds = [(p["kind"], p["content"].count("\n")) for p in built.passages]
    assert kinds[-4:] == [("text", 0), ("verse", 3), ("verse", 3), ("text", 0)]
    verse = next(p for p in built.passages if "crocodile" in p["content"])
    assert verse["content"].splitlines()[1] == "Improve his shining tail,"

    # A copy from before has spaces in these places. It is the same book, with the same passages.
    flat = book(CROCODILE.replace("\n", " "))
    assert built.book["id"] == flat.book["id"]
    assert [p["id"] for p in built.passages] == [p["id"] for p in flat.passages]
    assert [len(p["content"]) for p in built.passages] == [len(p["content"]) for p in flat.passages]


@pytest.mark.parametrize(
    "body",
    [
        # One sentence on each line: the file does not wrap its prose at a column.
        "<p>Meera went up.\nThe lamp was heavy and the steps were dark.\nShe sang.</p>",
        # Names at the start of the lines, but each line is full.
        "<p>“No, I didn’t,” said Alice: “I don’t think it’s at all a pity. I said\nWhat for?”</p>"
        "<p>She went on for a long time about the lamp and the steps, and then\nhe spoke.</p>",
    ],
)
def test_other_lines_in_a_paragraph_are_layout(body: str) -> None:
    page = PAGE_B.replace("<body>", f"<body>{body}", 1)
    built = build(epub(**{"OEBPS/b.xhtml": page}), "a.epub")
    assert not any("\n" in p["content"] for p in built.passages if p["seq"] > 4)


def test_long_verse_keeps_its_line_breaks() -> None:
    poem = "\n".join(f"    The lamp of night {i} burns above the river." for i in range(100))
    built = build(poem.encode(), "poem.txt")
    assert len(built.passages) > 1
    assert {p["kind"] for p in built.passages} == {"verse"}
    assert max(len(p["content"]) for p in built.passages) <= MAX_PASSAGE_CHARS
    lines = [line.strip() for line in poem.split("\n")]
    assert "\n".join(p["content"] for p in built.passages).split("\n") == lines
    # Lines that end no sentence are cut between lines too.
    built = build(poem.replace(".", ",").encode(), "poem.txt")
    lines = [line.replace(".", ",") for line in lines]
    assert "\n".join(p["content"] for p in built.passages).split("\n") == lines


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
        (b"\xff\xfea\x00b", "cut.txt", "not_text"),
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


def test_damaged_epub_parts_are_refused() -> None:
    data = bytearray(epub())
    # The compressed data of container.xml, the first file, starts after its header and name.
    data[30 + len("META-INF/container.xml")] = 0xFF
    assert code_of(bytes(data), "x.epub") == "bad_epub"
    for encoding in ("gb2312", "no-such-encoding"):
        wrong = CONTAINER.replace('"1.0"?', f'"1.0" encoding="{encoding}"?')
        assert code_of(epub(**{"META-INF/container.xml": wrong}), "x.epub") == "bad_epub"


def test_epub_contents_entry_can_point_to_the_body() -> None:
    nav = NAV.replace('"b.xhtml"', '"b.xhtml#three"')
    page = PAGE_B.replace("<body>", '<body id="three">')
    built = build(epub(**{"OEBPS/nav.xhtml": nav, "OEBPS/b.xhtml": page}), "x.epub")
    assert [c["title"] for c in built.chapters] == ["One", "Two", "Three"]
