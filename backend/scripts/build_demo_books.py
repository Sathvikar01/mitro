"""Make the two demonstration books from public-domain source texts.

Usage: python scripts/build_demo_books.py <alice source .txt> <home and the world source .txt>

The words of the books do not change. The script removes the distributor's notices and
trademarks, picture placeholders and typing marks for italics, and writes clean files.
"""

from __future__ import annotations

import html
import re
import sys
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "demo-books"


def body(path: str) -> str:
    raw = Path(path).read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    start = re.search(r"^\*\*\* ?START OF.*$", raw, re.M)
    end = re.search(r"^\*\*\* ?END OF.*$", raw, re.M)
    assert start and end, "source markers not found"
    return raw[start.end() : end.start()]


def alice(path: str) -> None:
    text = body(path)
    text = text[text.index("CHAPTER I.\nDown the Rabbit-Hole") :].replace("[Illustration]", "")
    parts = re.split(r"^(CHAPTER [IVX]+\.)\n(.+)\n", text, flags=re.M)[1:]
    chapters = [(parts[i], parts[i + 1].strip(), parts[i + 2]) for i in range(0, len(parts), 3)]
    assert len(chapters) == 12
    pages = {}
    for number, (label, title, content) in enumerate(chapters, start=1):
        blocks = [f"<h1>{label}<br/>{html.escape(title)}</h1>"]
        for paragraph in re.split(r"\n\s*\n", content):
            lines = [line for line in paragraph.split("\n") if line.strip()]
            if not lines:
                continue
            verse = len(lines) > 1 and all(line.startswith(" ") for line in lines)
            joined = ("<br/>\n" if verse else "\n").join(html.escape(x.strip()) for x in lines)
            joined = re.sub(r"_([^_]+)_", r"<i>\1</i>", joined)
            blocks.append(f'<p class="verse">{joined}</p>' if verse else f"<p>{joined}</p>")
        pages[f"chapter-{number:02d}.xhtml"] = (f"{label} {title}", "\n".join(blocks))
    write_epub(
        OUT / "alices-adventures-in-wonderland.epub",
        "Alice's Adventures in Wonderland",
        "Lewis Carroll",
        "urn:serene-reads:demo:alice",
        pages,
    )


def write_epub(
    path: Path, title: str, author: str, identifier: str, pages: dict[str, tuple[str, str]]
) -> None:
    head = '<?xml version="1.0" encoding="utf-8"?>\n'
    xhtml = '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">'
    items = "".join(
        f'<item id="c{i}" href="{name}" media-type="application/xhtml+xml"/>'
        for i, name in enumerate(pages)
    )
    refs = "".join(f'<itemref idref="c{i}"/>' for i in range(len(pages)))
    links = "".join(
        f'<li><a href="{name}">{html.escape(label)}</a></li>' for name, (label, _) in pages.items()
    )
    files = {
        "META-INF/container.xml": f'{head}<container version="1.0" '
        'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile '
        'full-path="book/package.opf" media-type="application/oebps-package+xml"/>'
        "</rootfiles></container>",
        "book/package.opf": f'{head}<package version="3.0" unique-identifier="id" '
        'xmlns="http://www.idpf.org/2007/opf"><metadata '
        f'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">{identifier}'
        f"</dc:identifier><dc:title>{html.escape(title)}</dc:title><dc:creator>{author}"
        '</dc:creator><dc:language>en</dc:language><meta property="dcterms:modified">'
        '2026-12-25T00:00:00Z</meta></metadata><manifest><item id="nav" href="nav.xhtml" '
        f'media-type="application/xhtml+xml" properties="nav"/>{items}</manifest>'
        f"<spine>{refs}</spine></package>",
        "book/nav.xhtml": f"{head}{xhtml}<head><title>Contents</title></head><body>"
        f'<nav epub:type="toc"><ol>{links}</ol></nav></body></html>',
    }
    for name, (label, content) in pages.items():
        files[f"book/{name}"] = (
            f"{head}{xhtml}<head><title>{html.escape(label)}</title></head>"
            f"<body>\n{content}\n</body></html>"
        )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("mimetype", "application/epub+zip", zipfile.ZIP_STORED)
        for name, content in files.items():
            archive.writestr(name, content)


def home_and_the_world(path: str) -> None:
    text = body(path)
    text = text[text.index("Chapter One\n") : text.rindex("The Home and the World by Rab")]
    text = re.sub(r"_{1,2}([^_]+?)_{1,2}", r"\1", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    header = "Title: The Home and the World\nAuthor: Rabindranath Tagore\nLanguage: English\n"
    header += "Edition: Translated by Surendranath Tagore, Macmillan, 1919\n\n"
    (OUT / "the-home-and-the-world.txt").write_text(header + text + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    alice(sys.argv[1])
    home_and_the_world(sys.argv[2])
    # README.md stands beside the books, and it names their source.
    for file in sorted(f for f in OUT.iterdir() if f.suffix != ".md"):
        data = file.read_bytes()
        if file.suffix == ".epub":
            with zipfile.ZipFile(file) as archive:
                data = b"".join(archive.read(name) for name in archive.namelist())
        assert b"utenberg" not in data
        print(file.name, file.stat().st_size)
