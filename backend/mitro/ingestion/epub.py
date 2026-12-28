"""EPUB parser. The archive is read in memory and never extracted to disk."""

from __future__ import annotations

import io
import posixpath
import re
import zipfile
import zlib
from itertools import pairwise
from urllib.parse import unquote
from xml.etree.ElementTree import Element, ParseError

from defusedxml import DefusedXmlException
from defusedxml import ElementTree as SafeXML
from selectolax.lexbor import LexborHTMLParser, LexborNode

from mitro.ingestion.model import Block, IngestionError, ParsedBook, ParsedChapter
from mitro.ingestion.text import classify, clean

MAX_ENTRIES = 5000
MAX_UNCOMPRESSED = 80 * 1024 * 1024
MAX_ENTRY = 20 * 1024 * 1024

_SELF_CLOSED = re.compile(r"<(a|b|i|em|p|div|span|strong|section|title|script|style)(\s[^<>]*)?/>")
_XML_DECLARATION = re.compile(r"^\s*<\?xml[^>]*\?>")
_BLOCKS = frozenset(
    [
        "address",
        "article",
        "aside",
        "blockquote",
        "body",
        "dd",
        "div",
        "dl",
        "dt",
        "figcaption",
        "figure",
        "footer",
        "header",
        "li",
        "main",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "tbody",
        "td",
        "th",
        "thead",
        "tr",
        "ul",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "hr",
    ]
)
_SKIP = frozenset(
    [
        "script",
        "style",
        "head",
        "nav",
        "svg",
        "math",
        "img",
        "audio",
        "video",
        "iframe",
        "object",
        "template",
    ]
)
_HEADINGS = frozenset(("h1", "h2", "h3", "h4", "h5", "h6"))
_LINE_BREAK = "\x1e"
_WRAP = "\x1f"  # The end of a line in the file. In most paragraphs it is layout, not text.
_FONT_OBFUSCATION = ("http://www.idpf.org/2008/embedding", "http://ns.adobe.com/pdf/enc#RC")


def parse_epub(data: bytes, filename: str) -> ParsedBook:
    archive = _open(data)
    _reject_drm(archive)
    container = _xml(archive, "META-INF/container.xml")
    opf_path = next((e.get("full-path") for e in container.iter() if _local(e) == "rootfile"), None)
    if not opf_path:
        raise IngestionError("bad_epub", "This EPUB has no package file.")
    opf = _xml(archive, opf_path)
    base = posixpath.dirname(opf_path)
    manifest = {
        e.get("id", ""): (_join(base, e.get("href", "")), e.get("properties") or "")
        for e in opf.iter()
        if _local(e) == "item"
    }
    spine = [
        manifest[ref][0]
        for e in opf.iter()
        if _local(e) == "itemref"
        and (ref := e.get("idref", "")) in manifest
        and "nav" not in manifest[ref][1].split()
    ]
    toc = _table_of_contents(archive, manifest)
    chapters = _chapters(archive, spine, toc)
    return ParsedBook(
        title=_meta(opf, "title") or filename.rsplit(".", 1)[0],
        author=_meta(opf, "creator"),
        language=(_meta(opf, "language") or "en")[:2].lower(),
        source_identifier=_meta(opf, "identifier"),
        edition_label=_meta(opf, "publisher"),
        chapters=chapters,
    )


def _open(data: bytes) -> zipfile.ZipFile:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as error:
        raise IngestionError("bad_epub", "This file is not a valid EPUB.") from error
    entries = archive.infolist()
    if len(entries) > MAX_ENTRIES or sum(e.file_size for e in entries) > MAX_UNCOMPRESSED:
        raise IngestionError("too_large", "This EPUB is too large when it is unpacked.")
    return archive


def _read(archive: zipfile.ZipFile, name: str) -> bytes:
    try:
        with archive.open(name) as handle:
            data = handle.read(MAX_ENTRY + 1)
    except (
        KeyError,
        RuntimeError,
        NotImplementedError,
        EOFError,
        zipfile.BadZipFile,
        zlib.error,
    ) as error:
        raise IngestionError("bad_epub", "Part of this EPUB cannot be read.") from error
    if len(data) > MAX_ENTRY:
        raise IngestionError("too_large", "One part of this EPUB is too large.")
    return data


def _xml(archive: zipfile.ZipFile, name: str) -> Element:
    data = _read(archive, name)
    try:
        return SafeXML.fromstring(data)
    # The parser gives a ValueError or a LookupError for an encoding that it does not know.
    except (ParseError, DefusedXmlException, ValueError, LookupError) as error:
        raise IngestionError("bad_epub", "This EPUB has damaged structure files.") from error


def _reject_drm(archive: zipfile.ZipFile) -> None:
    if "META-INF/encryption.xml" not in archive.namelist():
        return
    for element in _xml(archive, "META-INF/encryption.xml").iter():
        if _local(element) == "EncryptionMethod" and (
            element.get("Algorithm") not in _FONT_OBFUSCATION
        ):
            raise IngestionError(
                "drm_protected", "This book has copy protection, so Mitro cannot open it."
            )


def _local(element: Element) -> str:
    return element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""


def _join(base: str, href: str) -> str:
    return posixpath.normpath(posixpath.join(base, unquote(href.split("#", 1)[0])))


def _meta(opf: Element, name: str) -> str | None:
    for element in opf.iter():
        if _local(element) == name and element.text and clean(element.text):
            return clean(element.text)[:300]
    return None


def _table_of_contents(
    archive: zipfile.ZipFile, manifest: dict[str, tuple[str, str]]
) -> dict[str, dict[str, str]]:
    """Map document -> {fragment or "": title}."""
    entries: list[tuple[str, str]] = []
    for path, properties in manifest.values():
        if "nav" in properties.split():
            tree = _html(_read(archive, path))
            nav = tree.css_first('nav[epub\\:type="toc"]') or tree.css_first("nav")
            base = posixpath.dirname(path)
            for link in nav.css("a[href]") if nav else []:
                href = link.attributes.get("href") or ""
                entries.append((_target(base, href), clean(link.text())))
    if not entries:
        for path, _ in manifest.values():
            if path.endswith(".ncx"):
                base = posixpath.dirname(path)
                for point in _xml(archive, path).iter():
                    if _local(point) != "navPoint":
                        continue
                    label = next((e.text for e in point.iter() if _local(e) == "text"), "")
                    src = next((e.get("src") for e in point if _local(e) == "content"), "")
                    entries.append((_target(base, src or ""), clean(label or "")))
    toc: dict[str, dict[str, str]] = {}
    for target, title in entries:
        document, _, fragment = target.partition("#")
        if title:
            toc.setdefault(document, {}).setdefault(fragment, title[:300])
    return toc


def _target(base: str, href: str) -> str:
    fragment = unquote(href.split("#", 1)[1]) if "#" in href else ""
    return f"{_join(base, href)}#{fragment}"


def _html(data: bytes) -> LexborHTMLParser:
    text = _XML_DECLARATION.sub("", data.decode("utf-8", errors="replace"))
    return LexborHTMLParser(_SELF_CLOSED.sub(r"<\1\2></\1>", text))


def _chapters(
    archive: zipfile.ZipFile, spine: list[str], toc: dict[str, dict[str, str]]
) -> list[ParsedChapter]:
    chapters: list[ParsedChapter] = []
    bodies = [(path, body) for path in spine if (body := _html(_read(archive, path)).body)]
    width = _wrap_width([body for _, body in bodies])
    for path, body in bodies:
        marks = dict(toc.get(path, {}))
        # The walker sees only what is inside the body, so an entry for the body itself opens here.
        title = marks.pop("", None) or marks.pop(body.attributes.get("id") or "", None)
        if title or not chapters:
            chapters.append(ParsedChapter(title or "Beginning", location={"href": path}))
        walker = _Walker(path, chapters, marks, width, split_on_headings=not toc)
        walker.walk(body)
        walker.flush()
    return chapters


def _wrap_width(bodies: list[LexborNode]) -> int:
    """The column at which the file breaks the lines of its prose. 0 when it does not do that."""
    # A line that starts in the middle of a sentence was broken for the layout.
    breaks = [
        (line, following)
        for body in bodies
        for paragraph in body.css("p")
        if not paragraph.css_first("br")
        for line, following in pairwise(_lines(paragraph.text() or "", "\n"))
        if _first_letter(following).islower()
    ]
    if not breaks:
        return 0
    lengths = sorted(len(line) for line, _ in breaks)
    width = lengths[int(len(lengths) * 0.95)]  # One very long line says nothing about the others.
    early = sum(_stops_early(line, following, width) for line, following in breaks)
    return width if early < len(breaks) / 2 else 0


def _lines(text: str, separator: str) -> list[str]:
    return [line for part in text.split(separator) if (line := clean(part))]


def _first_letter(line: str) -> str:
    return next((c for c in line if c.isalpha()), "")


def _stops_early(line: str, following: str, width: int) -> bool:
    """The next word had room in this line."""
    return len(line) + 1 + len(following.split()[0]) <= width


def _is_stanza(lines: list[str], width: int) -> bool:
    """Verse in a file that wraps its prose: short lines that each start with a capital letter.

    In five lines or more, one can start differently, and some can fill the width.
    """
    if len(lines) < 2 or not width:
        return False
    other = sum(not _first_letter(line).isupper() for line in lines)
    early = [_stops_early(line, following, width) for line, following in pairwise(lines)]
    return (other == 0 and all(early)) or (
        len(lines) >= 5 and other <= 1 and sum(early) >= len(early) / 2
    )


class _Walker:
    """Collect block-level text in reading order and open a chapter at each contents entry."""

    def __init__(
        self,
        path: str,
        chapters: list[ParsedChapter],
        marks: dict[str, str],
        width: int,
        *,
        split_on_headings: bool,
    ) -> None:
        self.path = path
        self.chapters = chapters
        self.marks = marks
        self.width = width
        self.split_on_headings = split_on_headings
        self.buffer: list[str] = []
        self.element_id: str | None = None
        self.heading = False
        self.verse = False
        self.paragraph = False
        self.count = 0

    def walk(self, node: LexborNode) -> None:
        for child in node.iter(include_text=True):
            tag = child.tag
            if tag == "-text":
                text = child.text(deep=False) or ""
                self.buffer.append(text if self.verse else text.replace("\n", _WRAP))
                continue
            if tag in _SKIP or tag is None or tag.startswith("-"):
                continue
            attributes = child.attributes
            if "pg-boilerplate" in (attributes.get("class") or ""):
                continue
            if tag == "br":
                self.buffer.append(_LINE_BREAK)
                continue
            block = tag in _BLOCKS
            if block:
                self.flush()
            for key in (attributes.get("id"), attributes.get("name")):
                if key in self.marks:
                    # The anchor may sit inside a heading, so the block state must survive.
                    state = self.element_id, self.heading, self.verse, self.paragraph
                    self.flush()
                    self.element_id, self.heading, self.verse, self.paragraph = state
                    self._open(self.marks.pop(key), key)
            if block:
                self.element_id = attributes.get("id") or self.element_id
                self.heading = tag in _HEADINGS
                self.verse = tag == "pre"
                self.paragraph = tag == "p"
                if self.split_on_headings and tag in ("h1", "h2"):
                    title = clean((child.text() or "").replace("\n", " "))
                    if title:
                        self._open(title[:300], attributes.get("id"))
            self.walk(child)
            if block:
                self.flush()

    def _open(self, title: str, element_id: str | None) -> None:
        location = {"href": self.path}
        if element_id:
            location["element_id"] = element_id
        self.chapters.append(ParsedChapter(title, location=location))

    def flush(self) -> None:
        raw, self.buffer = "".join(self.buffer), []
        element_id, self.element_id = self.element_id, None
        heading, self.heading = self.heading, False
        preformatted, self.verse = self.verse, False
        paragraph, self.paragraph = self.paragraph, False
        lines = _lines(raw.replace(_LINE_BREAK, "\n").replace(_WRAP, " "), "\n")
        if not lines:
            return
        # Only <pre> and <br> say where a line ends. In a plain paragraph the shape has to show it.
        wrapped = _lines(raw, _WRAP)
        stanza = paragraph and len(lines) == 1 and _is_stanza(wrapped, self.width)
        if stanza:
            lines = wrapped
        verse = not heading and (preformatted or len(lines) > 1)
        text = "\n".join(lines) if verse else " ".join(lines)
        self.count += 1
        location: dict[str, object] = {"href": self.path, "block": self.count}
        if element_id:
            location["element_id"] = element_id
        kind = "heading" if heading else classify(text, verse=verse)
        self.chapters[-1].blocks.append(Block(text, kind, location, from_layout=stanza))
