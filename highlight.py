"""Clickable citations: render the cited PDF page as a PNG with the passage highlighted.
Owner: Ashwathi Akilan (A).   Test:  python highlight.py madrid_protocol_1991.pdf 5 "mineral resources"
"""
import sys

import pymupdf

import config


def page_png(file, page, passage, zoom=1.6):
    """Return PNG bytes of `page` (1-based) with the first ~12 words of the passage marked."""
    with pymupdf.open(config.LIBRARY_DIR / file) as doc:
        pg = doc[page - 1]
        words = passage.split()
        found = []
        # search progressively shorter snippets: exact long matches first, then shorter phrases
        for n in (12, 8, 5):
            for start in range(0, max(len(words) - n, 1), n):
                found += pg.search_for(" ".join(words[start:start + n]))
            if found:
                break
        for rect in found:
            pg.add_highlight_annot(rect)
        return pg.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")


if __name__ == "__main__":
    f, p, text = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    open("highlight_test.png", "wb").write(page_png(f, p, text))
    print("wrote highlight_test.png")
