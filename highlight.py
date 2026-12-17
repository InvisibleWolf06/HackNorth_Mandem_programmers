"""
highlight.py - clickable citations: render one PDF page as a PNG with the
cited passage highlighted in yellow (owner: Ashwathi).

app_backend.page_image() calls render(file, page, snippet).

Test from the terminal:
    python highlight.py madrid_protocol_1991.pdf 8 "Any activity relating to mineral resources"
Then open highlight_test.png - the passage should be yellow.
"""
import os
import re
import sys

import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
LIBRARY = os.path.join(HERE, "library")

# Snippet sizes (in words) tried from longest to shortest.
# If nothing gets highlighted, try (8, 5, 3).
SNIPPET_SIZES = (12, 8, 5)


def _resolve(file: str) -> str:
    """Accept a full path or just the file name in library/."""
    if os.path.exists(file):
        return file
    p = os.path.join(LIBRARY, os.path.basename(file))
    if os.path.exists(p):
        return p
    raise FileNotFoundError(f"PDF not found: {file}")


def _words(text: str):
    text = re.sub(r"(\w)-\s+(\w)", r"\1\2", text or "")
    return text.split()


def find_rects(page, snippet: str):
    """Find the passage on the page. Long text in a PDF breaks across lines,
    so search for short pieces of it and keep every piece that matches."""
    words = _words(snippet)
    if not words:
        return []
    for n in SNIPPET_SIZES:
        rects = []
        step = max(1, n // 2)
        for i in range(0, max(1, len(words) - n + 1), step):
            piece = " ".join(words[i:i + n])
            rects.extend(page.search_for(piece))
        if rects:
            return rects
    return []


def render(file: str, page: int, snippet: str, zoom: float = 1.5) -> bytes | None:
    """PNG bytes of PDF page `page` (counting from 1, as the viewer shows it)
    with `snippet` highlighted. Returns None if the page does not exist."""
    with pymupdf.open(_resolve(file)) as pdf:
        if not 1 <= int(page) <= len(pdf):
            return None
        pg = pdf[int(page) - 1]
        for r in find_rects(pg, snippet):
            annot = pg.add_highlight_annot(r)
            annot.set_colors(stroke=(1, 0.9, 0))
            annot.update()
        return pg.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")


# names app_backend also looks for
highlight_page = render
page_png = render


def main():
    if len(sys.argv) < 4:
        print('Usage: python highlight.py <file.pdf> <page> "<text to highlight>"')
        sys.exit(1)
    file, page, snippet = sys.argv[1], int(sys.argv[2]), " ".join(sys.argv[3:])
    with pymupdf.open(_resolve(file)) as pdf:
        hits = len(find_rects(pdf[page - 1], snippet)) if 1 <= page <= len(pdf) else 0
    png = render(file, page, snippet)
    if png is None:
        print(f"Page {page} does not exist in {file}.")
        sys.exit(1)
    out = os.path.join(HERE, "highlight_test.png")
    with open(out, "wb") as f:
        f.write(png)
    if hits:
        print(f"OK: {hits} highlight box(es) on page {page}. Open {out}")
    else:
        print(f"Saved {out} but NOTHING was highlighted. Check the page number, "
              f"or change SNIPPET_SIZES to (8, 5, 3).")


if __name__ == "__main__":
    main()
