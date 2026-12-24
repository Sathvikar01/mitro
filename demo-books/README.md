# Demo books

| File | Book | Source |
| --- | --- | --- |
| `alices-adventures-in-wonderland.epub` | Lewis Carroll, 1865 | Project Gutenberg |
| `the-home-and-the-world.txt` | Rabindranath Tagore, translated by Surendranath Tagore, 1919 | Project Gutenberg |

Both are in the public domain in India and the United States, see
[the audit](../docs/audit.md#3-demo-books). `backend/scripts/build_demo_books.py` made these files
from the originals. It removes every reference to Project Gutenberg, as its licence asks.
