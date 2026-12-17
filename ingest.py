"""Build the index: PDFs -> page text -> chunks (with page numbers) -> embeddings -> Chroma.
Owner: Ashwathi Akilan (A).   Run:  python ingest.py        (rebuild: python ingest.py --reset)
"""
import re
import sys

import chromadb
from llm_backend import ollama
import pymupdf

import config

# Short names shown in citations. Key = PDF file name in library/.
DOC_NAMES = {
    "antarctic_treaty_1959.pdf": "Antarctic Treaty 1959",
    "madrid_protocol_1991.pdf": "Madrid Protocol 1991",
    "svalbard_treaty_1920.pdf": "Svalbard Treaty 1920",
    "svalbard_environmental_protection_act.pdf": "Svalbard Environmental Protection Act 2001",
    "polar_expeditions_manual.pdf": "RGS Polar Expeditions Manual",
    "honda_eu2200i_manual.pdf": "Honda EU2200i Manual",
}


def clean(text: str) -> str:
    text = text.replace("\u00ad", "")                    # soft hyphens
    text = re.sub(r"-\n(\w)", r"\1", text)               # join words split across lines
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()


def chunk_page(words, size, overlap):
    step = size - overlap
    for start in range(0, max(len(words), 1), step):
        piece = words[start:start + size]
        if len(piece) < 25 and start > 0:                  # tiny tail, already covered by overlap
            break
        yield " ".join(piece)


def embed(texts, prefix):
    # nomic-embed-text expects these task prefixes
    out = ollama.embed(model=config.EMBED_MODEL, input=[prefix + t for t in texts])
    return out["embeddings"]


def main():
    client = chromadb.PersistentClient(path=str(config.INDEX_DIR))
    if "--reset" in sys.argv:
        try:
            client.delete_collection(config.COLLECTION)
        except Exception:
            pass
    col = client.get_or_create_collection(config.COLLECTION, metadata={"hnsw:space": "cosine"})

    pdfs = sorted(config.LIBRARY_DIR.glob("*.pdf"))
    if not pdfs:
        sys.exit("No PDFs in library/. Download them first (see sources.md).")

    total = 0
    for pdf in pdfs:
        doc_name = DOC_NAMES.get(pdf.name, pdf.stem)
        ids, texts, metas = [], [], []
        with pymupdf.open(pdf) as doc:
            empty = 0
            for pno, page in enumerate(doc, start=1):
                text = clean(page.get_text("text"))
                if len(text) < 40:
                    empty += 1
                    continue
                for i, piece in enumerate(chunk_page(text.split(), config.CHUNK_WORDS, config.OVERLAP_WORDS)):
                    ids.append(f"{pdf.stem}-p{pno}-c{i}")
                    texts.append(piece)
                    metas.append({"doc": doc_name, "file": pdf.name, "page": pno})
            if empty > len(doc) / 2:
                print(f"  WARNING {pdf.name}: {empty}/{len(doc)} pages have no text (scanned?)")
        for b in range(0, len(texts), 32):                  # batches keep memory low
            col.upsert(ids=ids[b:b + 32], documents=texts[b:b + 32],
                       embeddings=embed(texts[b:b + 32], "search_document: "),
                       metadatas=metas[b:b + 32])
        print(f"{doc_name}: {len(texts)} chunks")
        total += len(texts)
    print(f"Done. {total} chunks in {config.INDEX_DIR}")


if __name__ == "__main__":
    main()
