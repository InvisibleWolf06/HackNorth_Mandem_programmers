"""Shared settings. Owner: P Shreyas (B). Change values here, never inside other files."""
from pathlib import Path

ROOT = Path(__file__).parent
LIBRARY_DIR = ROOT / "library"          # the 6 PDFs live here
INDEX_DIR = ROOT / "index"              # Chroma writes here
COLLECTION = "fieldbook"

# Models (pulled once with `ollama pull ...`)
LLM_MODEL = "qwen2.5:3b"                # best fit for the RTX 3050
FALLBACK_MODEL = "qwen2.5:3b"           # used if the chosen model is not pulled (e.g. llama3.2:3b)
EMBED_MODEL = "nomic-embed-text"
NUM_CTX = 4096
TEMPERATURE = 0.0

# Chunking
CHUNK_WORDS = 380                       # ~500 tokens
OVERLAP_WORDS = 60                      # ~80 tokens

# Retrieval and the refusal gate
TOP_K = 5                               # passages retrieved
SEND_K = 4                              # passages sent to the LLM
GATE_THRESHOLD = 0.55                   # best similarity below this -> refuse (tune with eval.py)
GREEN_AT = 0.70                         # meter: >= green, >= GATE amber, else red

SAFETY_WORDS = [
    "frostbite", "hypothermia", "whiteout", "injury", "injured", "bleeding",
    "crevasse", "polar bear", "avalanche", "emergency", "carbon monoxide", "fire",
]
SAFETY_NOTE = "Follow your station's emergency plan and contact your doctor or base."
REFUSAL = "Not in the library."
