"""
ingest.py - reads every PDF in library/, cuts it into chunks and stores them
in a Chroma index in index/ (owner: Ashwathi).

Usage:
    python ingest.py            add/refresh the index
    python ingest.py --reset    delete the old index and build it again

Test mode (no Ollama needed):
    cmd:        set FIELDBOOK_FAKE=1
    PowerShell: $env:FIELDBOOK_FAKE="1"
In test mode the embeddings are simple word hashes. They prove the code runs,
but never tune anything or report scores from them.
"""
import argparse
import hashlib
import os
import re
import shutil
import sys
from pathlib import Path

import chromadb
import pymupdf

HERE = Path(__file__).resolve().parent
LIBRARY = HERE / "library"
INDEX_DIR = HERE / "index"
COLLECTION = "fieldbook"

# Settings: taken from config.py when it has them, otherwise these defaults.
try:
    import config  # Shreyas's file
except ImportError:
    config = None
CHUNK_WORDS = getattr(config, "CHUNK_WORDS", 380)      # about 500 tokens
OVERLAP_WORDS = getattr(config, "OVERLAP_WORDS", 60)
EMBED_MODEL = getattr(config, "EMBED_MODEL", "nomic-embed-text")
COLLECTION = getattr(config, "COLLECTION", COLLECTION)
FAKE = os.environ.get("FIELDBOOK_FAKE") == "1"
SHORT_PAGE = 150                                        # words; shorter pages borrow from the next page

# File name in library/  ->  label shown in citations, e.g. [Madrid Protocol 1991, p.5]
DOC_NAMES = {
    "antarctic_treaty_1959.pdf": "Antarctic Treaty 1959",
    "madrid_protocol_1991.pdf": "Madrid Protocol 1991",
    "svalbard_treaty_1920.pdf": "Svalbard Treaty 1920",
    "svalbard_environmental_protection_act.pdf": "Svalbard Environmental Protection Act 2001",
    "polar_expeditions_manual.pdf": "RGS Polar Expeditions Manual",
    "honda_eu2200i_manual.pdf": "Honda EU2200i Manual",
    # extra documents
    "unis_safety_instruction_2018.pdf": "UNIS Safety Instruction 2018",
    "aarhus_arctic_fieldwork_guide.pdf": "Aarhus Arctic Fieldwork Guide",
    "usap_peninsula_field_manual_2026.pdf": "USAP Peninsula Field Manual 2026",
    "antarctic_visitor_guidelines.pdf": "Antarctic Visitor Guidelines",
    "atcm_visitor_guidelines_2011.pdf": "ATCM Visitor Guidelines 2011",
    "unis_polar_bear_safety_2023.pdf": "UNIS Polar Bear Safety 2023",
    "svalbard_firearms_guidelines.pdf": "Svalbard Firearms Guidelines",
}

# Which region each document belongs to (used by conflict.py).
REGION = {
    "antarctic_treaty_1959.pdf": "Antarctica",
    "madrid_protocol_1991.pdf": "Antarctica",
    "usap_peninsula_field_manual_2026.pdf": "Antarctica",
    "antarctic_visitor_guidelines.pdf": "Antarctica",
    "atcm_visitor_guidelines_2011.pdf": "Antarctica",
    "svalbard_treaty_1920.pdf": "Svalbard",
    "svalbard_environmental_protection_act.pdf": "Svalbard",
    "unis_safety_instruction_2018.pdf": "Svalbard",
    "unis_polar_bear_safety_2023.pdf": "Svalbard",
    "svalbard_firearms_guidelines.pdf": "Svalbard",
}


def clean(text: str) -> str:
    """Join hyphenated line breaks and squash whitespace."""
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    text = text.replace("\u00ad", "")          # soft hyphens
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def chunk_words(words, size=CHUNK_WORDS, overlap=OVERLAP_WORDS):
    """Cut a list of words into overlapping chunks."""
    step = max(1, size - overlap)
    for start in range(0, len(words), step):
        piece = words[start:start + size]
        if piece:
            yield " ".join(piece)
        if start + size >= len(words):
            break


# A heading that starts a legal article: "ARTICLE 11", or "Article 9." / "Article I" right after a sentence ends.
# Cross-references inside a sentence ("as set out in Article 1") are not headings and are left alone.
ARTICLE_RE = re.compile(r"(?=\bARTICLE\s+(?:\d+|[IVXL]+)\b)|(?<=[.:;]\s)(?=Article\s+(?:\d+|[IVXL]+)\b)")
CONTINUE_MAX = 120   # words taken from the next page to finish an article cut by a page break
MIN_PART = 12      # a fragment shorter than this (a bare heading) joins its neighbour

_EN = set("the of and to in is that for be by with shall any or which this are as on not".split())
_FOREIGN = set("le la les des du et dans aux pour sur une est par qui ne der die das und zu ist nicht mit".split())


def foreign_page(text: str) -> bool:
    """A page in French or German (e.g. the parallel French text of a bilingual treaty). Searching it only
    duplicates the English text and pushes other passages out, so it is left out of the index."""
    w = re.findall(r"[a-zà-ÿ]+", text.lower())
    if len(w) < 40:
        return False
    en = sum(x in _EN for x in w) / len(w)
    fo = sum(x in _FOREIGN for x in w) / len(w)
    return fo > 0.10 and fo > en


def split_articles(words: list[str]) -> list[list[str]]:
    """Cut a page of a treaty or law at its article headings, so each passage holds one article: a short
    rule (e.g. "no naval base") is then not drowned out by the other articles sharing its page."""
    text = " ".join(words)
    parts = [p.split() for p in ARTICLE_RE.split(text) if p.strip()]
    if len(parts) < 2:
        return [words]
    out: list[list[str]] = []
    for p in parts:
        if out and len(out[-1]) < MIN_PART:
            out[-1] += p
        else:
            out.append(p)
    if len(out) > 1 and len(out[-1]) < MIN_PART:
        last = out.pop()
        out[-1] += last
    return out


def read_pdf(path: Path):
    """Return a list of (page_number, chunk_text). Pages count from 1,
    the same number the PDF viewer shows."""
    out = []
    with pymupdf.open(path) as doc:
        pages = [clean(p.get_text("text")) for p in doc]
    for i, text in enumerate(pages, start=1):
        if len(text) < 30 or foreign_page(text):     # blank, picture-only or a parallel-translation page
            continue
        words = text.split()
        if len(words) < SHORT_PAGE and i < len(pages):
            # short page (manual steps often run over a page break): add the start of the next page,
            # the citation still points at this page
            words += pages[i].split()[:SHORT_PAGE]
        parts = split_articles(words)
        if (len(parts) > 1 and i < len(pages) and parts[-1] and not re.search(r"[.;:!?)\]]$", parts[-1][-1])
                and not foreign_page(pages[i])):
            # an article cut by the page break ("...they may carry" | "on there ... mining operations."):
            # finish its sentence from the next page, so the rule isn't split in two halves that each make no sense
            nxt = pages[i].split()
            end = next((k for k, w in enumerate(nxt[:CONTINUE_MAX]) if re.search(r"[.;!?]$", w)), None)
            parts[-1] = parts[-1] + nxt[:(end + 1) if end is not None else CONTINUE_MAX]
        for part in parts:
            for chunk in chunk_words(part):
                out.append((i, chunk))
    return out


def fake_embed(texts, dim=256):
    """Test-mode embedding: hashed bag of words, normalised. No Ollama needed."""
    vecs = []
    for t in texts:
        v = [0.0] * dim
        for w in re.findall(r"[a-z0-9]+", t.lower()):
            h = int(hashlib.md5(w.encode()).hexdigest(), 16)
            v[h % dim] += 1.0
        norm = sum(x * x for x in v) ** 0.5 or 1.0
        vecs.append([x / norm for x in v])
    return vecs


def real_embed(texts):
    import ollama
    try:
        res = ollama.embed(model=EMBED_MODEL, input=texts)
        return res["embeddings"]
    except AttributeError:  # older ollama package
        return [ollama.embeddings(model=EMBED_MODEL, prompt=t)["embedding"] for t in texts]


def embed(texts, title: str | None = None):
    """nomic-embed-text wants a task prefix; answer.py uses "search_query: " for questions.
    Each passage is embedded with its document's title in front (a "contextual chunk header"): many passages never
    name their subject ("the territories specified in Article 1"), so the title tells the search what they're about.
    The stored text, which the model reads and quotes, stays unchanged."""
    head = (title + ". ") if title else ""
    return fake_embed(texts) if FAKE else real_embed(["search_document: " + head + t for t in texts])


CODE_EXT = {".c", ".h", ".cpp", ".cc", ".hpp", ".py", ".js", ".ts", ".java", ".go", ".rs", ".cs", ".sh", ".rb",
            ".php", ".kt", ".swift", ".m", ".sql", ".html", ".css", ".json", ".yaml", ".yml", ".toml", ".ini"}
TEXT_EXT = {".txt", ".md", ".csv", ".log", ".rst"}
SUPPORTED = {".pdf"} | CODE_EXT | TEXT_EXT
CODE_LINES, CODE_OVERLAP = 40, 8


def is_code(name: str) -> bool:
    return Path(name).suffix.lower() in CODE_EXT


def library_files():
    return {p.name: p for p in LIBRARY.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED} if LIBRARY.exists() else {}


def read_text(path: Path):
    """Code and text files: chunks of lines. 'page' is the first line number of the chunk, and each line
    carries its number so answers can cite exact lines."""
    raw = path.read_bytes().decode("utf-8", errors="replace")
    lines = raw.splitlines()
    out = []
    if is_code(path.name):
        step = CODE_LINES - CODE_OVERLAP
        for start in range(0, max(1, len(lines)), step):
            part = lines[start:start + CODE_LINES]
            if not any(l.strip() for l in part):
                continue
            body = "\n".join(f"{start + k + 1}: {l}" for k, l in enumerate(part))
            out.append((start + 1, f"File {path.name}, lines {start + 1}-{start + len(part)}:\n{body}"))
            if start + CODE_LINES >= len(lines):
                break
    else:   # prose: paragraphs of about CHUNK_WORDS words, tagged with their first line
        buf, first = [], 1
        for i, line in enumerate(lines, start=1):
            if not buf:
                first = i
            buf += line.split()
            if len(buf) >= CHUNK_WORDS or (not line.strip() and len(buf) > CHUNK_WORDS // 2):
                out.append((first, " ".join(buf)))
                buf = buf[-OVERLAP_WORDS:] if len(buf) >= CHUNK_WORDS else []
        if buf:
            out.append((first, " ".join(buf)))
    return out


def label_for(name: str) -> str:
    """Citation label: from DOC_NAMES, else made from the file name (new uploads work too).
    Code and text files keep their real file name, e.g. main.c."""
    if Path(name).suffix.lower() != ".pdf":
        return name
    return DOC_NAMES.get(name) or Path(name).stem.replace("_", " ").replace("-", " ").title()


def region_for(name: str) -> str:
    if name in REGION:
        return REGION[name]
    n = name.lower()
    if any(w in n for w in ("svalbard", "spitsbergen", "longyearbyen", "unis")):
        return "Svalbard"
    if any(w in n for w in ("antarc", "atcm", "usap", "madrid")):
        return "Antarctica"
    return "General"


def open_collection():
    client = chromadb.PersistentClient(path=str(INDEX_DIR))
    return client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})


def index_file(col, pdf: Path) -> int:
    """(Re)index one PDF. Returns the number of chunks, 0 if it has no text layer."""
    name = pdf.name
    label = label_for(name)
    chunks = read_pdf(pdf) if pdf.suffix.lower() == ".pdf" else read_text(pdf)
    if not chunks:
        return 0
    col.delete(where={"file": name})          # remove any old chunks of this file
    batch = 32
    for b in range(0, len(chunks), batch):
        part = chunks[b:b + batch]
        texts = [c for _, c in part]
        col.add(
            ids=[f"{name}::{b + k}" for k in range(len(part))],
            documents=texts,
            embeddings=embed(texts, label),
            metadatas=[{"file": name, "doc": label, "page": p, "region": region_for(name),
                        "kind": "code" if is_code(name) else ("pdf" if name.lower().endswith(".pdf") else "text")}
                       for p, _ in part],
        )
    return len(chunks)


def indexed_files(col) -> set:
    return {m["file"] for m in col.get(include=["metadatas"])["metadatas"]}


def sync(only=None) -> list:
    """Index every PDF in library/ that is not in the index yet (or just `only`, a list of file names).
    Drops chunks of PDFs that were removed. Returns [(label, chunks)] for what was indexed."""
    col = open_collection()
    have = indexed_files(col)
    on_disk = library_files()
    for gone in have - set(on_disk):
        col.delete(where={"file": gone})
    todo = [on_disk[n] for n in (only or sorted(set(on_disk) - have)) if n in on_disk]
    return [(label_for(p.name), index_file(col, p)) for p in todo]


def main():
    ap = argparse.ArgumentParser(description="Build the Fieldbook index from library/")
    ap.add_argument("--reset", action="store_true", help="delete index/ and rebuild")
    args = ap.parse_args()

    if not LIBRARY.is_dir():
        sys.exit(f"No library folder at {LIBRARY}. Put the PDFs there first.")

    if args.reset and INDEX_DIR.exists():
        shutil.rmtree(INDEX_DIR)
        print("Old index deleted.")

    col = open_collection()

    pdfs = sorted(LIBRARY.glob("*.pdf"))
    if not pdfs:
        sys.exit("library/ has no PDFs.")

    print(f"Mode: {'TEST (FIELDBOOK_FAKE=1)' if FAKE else 'REAL (Ollama ' + EMBED_MODEL + ')'}")
    total = 0
    for pdf in pdfs:
        n = index_file(col, pdf)
        if not n:
            print(f"WARNING {pdf.name}: no text (scanned?). Swap it for its backup link.")
            continue
        print(f"{label_for(pdf.name):<40} {n:>4} chunks")
        total += n

    print(f"Done: {total} chunks in {INDEX_DIR}")


if __name__ == "__main__":
    main()
