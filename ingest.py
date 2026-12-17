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
FAKE = os.environ.get("FIELDBOOK_FAKE") == "1"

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
    "atcm_visitor_guidelines_2011.pdf": "ATCM Visitor Guidelines 2011",
    "unis_polar_bear_safety_2023.pdf": "UNIS Polar Bear Safety 2023",
    "svalbard_firearms_guidelines.pdf": "Svalbard Firearms Guidelines",
    # station guidelines
    "nysmac_handbook_2023.pdf": "NySMAC Handbook 2023",
    "awipev_station_rules_2015.pdf": "AWIPEV Station Rules 2015",
    # equipment manuals
    "acr_resqlink_plb_manual.pdf": "ACR ResQLink PLB Manual",
    "garmin_inreach_mini2_manual.pdf": "Garmin inReach Mini 2 Manual",
}

# Which region each document belongs to (used by conflict.py).
REGION = {
    "antarctic_treaty_1959.pdf": "Antarctica",
    "madrid_protocol_1991.pdf": "Antarctica",
    "usap_peninsula_field_manual_2026.pdf": "Antarctica",
    "atcm_visitor_guidelines_2011.pdf": "Antarctica",
    "svalbard_treaty_1920.pdf": "Svalbard",
    "svalbard_environmental_protection_act.pdf": "Svalbard",
    "unis_safety_instruction_2018.pdf": "Svalbard",
    "unis_polar_bear_safety_2023.pdf": "Svalbard",
    "svalbard_firearms_guidelines.pdf": "Svalbard",
    "nysmac_handbook_2023.pdf": "Svalbard",
    "awipev_station_rules_2015.pdf": "Svalbard",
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


def read_pdf(path: Path):
    """Return a list of (page_number, chunk_text). Pages count from 1,
    the same number the PDF viewer shows."""
    out = []
    with pymupdf.open(path) as doc:
        for i, page in enumerate(doc, start=1):
            text = clean(page.get_text("text"))
            if len(text) < 30:          # blank or picture-only page
                continue
            for chunk in chunk_words(text.split()):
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


def embed(texts):
    return fake_embed(texts) if FAKE else real_embed(texts)


def main():
    ap = argparse.ArgumentParser(description="Build the Fieldbook index from library/")
    ap.add_argument("--reset", action="store_true", help="delete index/ and rebuild")
    args = ap.parse_args()

    if not LIBRARY.is_dir():
        sys.exit(f"No library folder at {LIBRARY}. Put the PDFs there first.")

    if args.reset and INDEX_DIR.exists():
        shutil.rmtree(INDEX_DIR)
        print("Old index deleted.")

    client = chromadb.PersistentClient(path=str(INDEX_DIR))
    col = client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})

    pdfs = sorted(LIBRARY.glob("*.pdf"))
    if not pdfs:
        sys.exit("library/ has no PDFs.")

    print(f"Mode: {'TEST (FIELDBOOK_FAKE=1)' if FAKE else 'REAL (Ollama ' + EMBED_MODEL + ')'}")
    total = 0
    for pdf in pdfs:
        name = pdf.name
        if name not in DOC_NAMES:
            print(f"WARNING {name}: not in DOC_NAMES, skipped. Rename it or add it to DOC_NAMES.")
            continue
        label = DOC_NAMES[name]
        chunks = read_pdf(pdf)
        if not chunks:
            print(f"WARNING {name}: no text (scanned?). Swap it for its backup link.")
            continue

        # remove any old chunks of this file, then add the new ones
        col.delete(where={"file": name})
        batch = 32
        for b in range(0, len(chunks), batch):
            part = chunks[b:b + batch]
            texts = [c for _, c in part]
            col.add(
                ids=[f"{name}::{b + k}" for k in range(len(part))],
                documents=texts,
                embeddings=embed(texts),
                metadatas=[{"file": name, "doc": label, "page": p,
                            "region": REGION.get(name, "General")} for p, _ in part],
            )
        pages = len({p for p, _ in chunks})
        print(f"{label:<40} {len(chunks):>4} chunks  ({pages} pages with text)")
        total += len(chunks)

    print(f"Done: {total} chunks in {INDEX_DIR}")


if __name__ == "__main__":
    main()
