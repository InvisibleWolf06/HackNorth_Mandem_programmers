"""Shared settings. Owner: P Shreyas (B). Change values here, never inside other files."""
import os
from pathlib import Path


def _env(name, default, cast=str):
    """sweep.py overrides settings through FIELDBOOK_<NAME> environment variables."""
    v = os.environ.get("FIELDBOOK_" + name)
    return default if v is None else (v == "1" if cast is bool else cast(v))


ROOT = Path(__file__).parent
LIBRARY_DIR = ROOT / "library"          # the 6 PDFs live here
INDEX_DIR = ROOT / "index"              # Chroma writes here
COLLECTION = _env("COLLECTION", "fieldbook")

# Models (pulled once with `ollama pull ...`)
LLM_MODEL = "qwen2.5:3b"                # best fit for the RTX 3050
FALLBACK_MODEL = "qwen2.5:3b"           # used if the chosen model is not pulled (e.g. llama3.2:3b)
TRANSLATE_MODEL = _env("TRANSLATE_MODEL", "gemma3:4b")   # multilingual model for Hindi / Tamil / Telugu answers
EMBED_MODEL = "nomic-embed-text"
NUM_CTX = 4096
TEMPERATURE = 0.0

# Chunking
CHUNK_WORDS = _env("CHUNK_WORDS", 380, int)                      # ~500 tokens
OVERLAP_WORDS = _env("OVERLAP_WORDS", 60, int)                     # ~80 tokens

# Retrieval and the refusal gate
USE_HYBRID = _env("HYBRID", False, bool)       # BM25 keyword candidates (off: no gain on our test, see eval/sweep.md)
USE_RERANK = _env("RERANK", False, bool)       # cross-encoder re-rank (off: 17/20 -> 14/20 on our test)
RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"   # 90 MB, CPU, cached after first run
RERANK_FLOOR = 0.25                     # re-ranker relevance below this on the best passage -> refuse
FUSION = (2, 1, 2)                      # rank-fusion weights: dense, BM25, re-ranker
PRIMARY_DOCS = {"Antarctic Treaty 1959", "Madrid Protocol 1991", "Svalbard Treaty 1920",
                "Svalbard Environmental Protection Act 2001"}
PRIMARY_BOOST = 0.008                   # fusion bonus for a relevant passage from a treaty or law
CANDIDATES = 20                         # passages scored by the re-ranker
# Old names used inside the documents: added to the search text (not shown to the model).
SYNONYMS = {
    "svalbard": "Spitsbergen",            # the 1920 treaty calls the archipelago Spitsbergen
    "generator": "engine",
    "motorised": "motor traffic",
    "mining": "mineral resource activities",   # the Madrid Protocol never says "mining"
    " mine ": "mineral resource activities",
}
TOP_K = 5                               # passages returned (shown as sources)
SEND_K = 4                              # passages sent to the LLM
GATE_THRESHOLD = _env("THRESHOLD", 0.60, float)                  # best similarity below this -> refuse (tune with eval.py)
GREEN_AT = 0.75                         # meter: >= green, >= GATE amber, else red

SAFETY_WORDS = [
    "frostbite", "hypothermia", "whiteout", "injury", "injured", "bleeding",
    "crevasse", "polar bear", "avalanche", "emergency", "carbon monoxide", "fire",
]
SAFETY_NOTE = "Follow your station's emergency plan and contact your doctor or base."
REFUSAL = "Not in the library."

# Hybrid mode: when the laptop is online, questions the library can't answer are looked up on the web
# (web.py), labelled as web sources. Offline it uses the library only. FIELDBOOK_ONLINE=0 switches it off.
ONLINE_AGENT = _env("ONLINE", True, bool)
