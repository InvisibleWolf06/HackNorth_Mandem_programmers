"""app_backend.py (Akhil): thin adapter between app.py / eval.py and the answer engine.

app.py and eval.py only talk to ask(). It calls Shreyas's answer.answer() when it
exists, and falls back to a word-matching stand-in when FIELDBOOK_FAKE=1 or answer.py
is missing, so the UI and the scorer run on laptops without models.

GUESS: the real answer.answer(question) returns a dict with keys
  answer (str), refused (bool), hits (list of dicts with doc, page, text, score, file).
If Shreyas's names differ, fix them in _normalise() only.
"""
from __future__ import annotations

import glob
import inspect
import os
import re
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
LIBRARY = os.path.join(ROOT, "library")
REFUSAL = "Not in the library."

# GUESS: must match DOC_NAMES in ingest.py (file name -> citation label).
DOC_NAMES = {
    "antarctic_treaty_1959.pdf": "Antarctic Treaty 1959",
    "madrid_protocol_1991.pdf": "Madrid Protocol 1991",
    "svalbard_treaty_1920.pdf": "Svalbard Treaty 1920",
    "svalbard_environmental_protection_act.pdf": "Svalbard Environmental Protection Act 2001",
    "polar_expeditions_manual.pdf": "RGS Polar Expeditions Manual",
    "honda_eu2200i_manual.pdf": "Honda EU2200i Manual",
    # added by the data branch (labels match ingest.py)
    "unis_safety_instruction_2018.pdf": "UNIS Safety Instruction 2018",
    "aarhus_arctic_fieldwork_guide.pdf": "Aarhus Arctic Fieldwork Guide",
    "usap_peninsula_field_manual_2026.pdf": "USAP Peninsula Field Manual 2026",
    "antarctic_visitor_guidelines.pdf": "Antarctic Visitor Guidelines",
    "atcm_visitor_guidelines_2011.pdf": "ATCM Visitor Guidelines 2011",
    "unis_polar_bear_safety_2023.pdf": "UNIS Polar Bear Safety 2023",
    "svalbard_firearms_guidelines.pdf": "Svalbard Firearms Guidelines",
}
ANTARCTIC = {"Antarctic Treaty 1959", "Madrid Protocol 1991"}
SVALBARD = {"Svalbard Treaty 1920", "Svalbard Environmental Protection Act 2001"}
SAFETY_WORDS = ("frostbite", "hypothermia", "whiteout", "crevasse", "polar bear",
                "injury", "emergency", "rescue", "carbon monoxide", "fire", "storm")
SAFETY_LINE = "Follow your station's emergency plan and contact your field leader or rescue service."

try:
    import config  # Shreyas
except Exception:  # noqa: BLE001
    config = None

DEFAULT_THRESHOLD = getattr(config, "GATE_THRESHOLD", 0.55)
GREEN_AT = getattr(config, "GREEN_AT", DEFAULT_THRESHOLD + 0.15)
def _installed_models() -> list[str]:
    """Chat models pulled in Ollama, the configured one first (embedding models left out)."""
    first = getattr(config, "LLM_MODEL", "qwen2.5:3b")
    try:
        import ollama
        names = [m.model for m in ollama.list().models if "embed" not in m.model]
    except Exception:  # noqa: BLE001
        names = []
    names = [n.removesuffix(":latest") for n in names]
    return [first] + [n for n in names if n != first]


MODELS = _installed_models()
MODELS_ALL = set(MODELS)


def _label(name: str) -> str:
    try:
        import ingest
        return ingest.label_for(name)
    except Exception:  # noqa: BLE001
        return DOC_NAMES.get(name, name)


def fake_mode() -> bool:
    return os.environ.get("FIELDBOOK_FAKE", "") == "1"


def doc_file(label: str) -> str | None:
    for f, name in DOC_NAMES.items():
        if name == label:
            return os.path.join(LIBRARY, f)
    if os.path.isfile(os.path.join(LIBRARY, label)):        # code and text files are labelled by file name
        return os.path.join(LIBRARY, label)
    return None


def code_view(file: str, line: int, snippet: str = "", before: int = 6, after: int = 34) -> dict | None:
    """Lines around a cited line of a code or text file, for the viewer. Marks the lines the passage covers."""
    try:
        lines = open(file, encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return None
    line = max(1, int(line or 1))
    start, end = max(1, line - before), min(len(lines), line + after)
    cited = set(range(line, min(len(lines), line + 39) + 1))
    return {"start": start, "end": end, "total": len(lines), "cited": cited,
            "lines": [(n, lines[n - 1]) for n in range(start, end + 1)]}


# ---------------------------------------------------------------- stand-in engine
_PAGES: list[dict] | None = None
_STOP = set("the a an of to in and or is are be for on at by with what how do does i can "
            "it as from that this which who when where why if my me we you any".split())


def _words(s: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in _STOP and len(w) > 1]


def _load_pages() -> list[dict]:
    global _PAGES
    if _PAGES is None:
        _PAGES = []
        try:
            import pymupdf as fitz  # PyMuPDF
        except Exception:  # noqa: BLE001
            return _PAGES
        for path in sorted(glob.glob(os.path.join(LIBRARY, "*.pdf"))):
            label = DOC_NAMES.get(os.path.basename(path), os.path.basename(path))
            try:
                with fitz.open(path) as pdf:
                    for i, page in enumerate(pdf, start=1):
                        text = " ".join(page.get_text().split())
                        if text:
                            _PAGES.append({"doc": label, "page": i, "text": text,
                                           "file": path, "words": set(_words(text))})
            except Exception:  # noqa: BLE001
                continue
    return _PAGES


def _fake_answer(question: str, threshold: float) -> dict:
    q = set(_words(question))
    hits = []
    for p in _load_pages():
        if not q:
            break
        score = len(q & p["words"]) / len(q)
        if score:
            hits.append({**p, "score": round(score, 3)})
    hits.sort(key=lambda h: h["score"], reverse=True)
    hits = hits[:5]
    for h in hits:
        h.pop("words", None)
        h["text"] = _best_snippet(h["text"], q)
    best = hits[0]["score"] if hits else 0.0
    if not hits or best < threshold:
        return {"answer": REFUSAL, "refused": True, "hits": hits, "best": best}
    top = hits[0]
    ans = f"{top['text']} [{top['doc']}, p.{top['page']}]"
    return {"answer": ans, "refused": False, "hits": hits, "best": best}


def _best_snippet(text: str, q: set[str], size: int = 60) -> str:
    words = text.split()
    if len(words) <= size:
        return text
    best_i, best_n = 0, -1
    for i in range(0, len(words) - size + 1, 10):
        n = len(q & set(_words(" ".join(words[i:i + size]))))
        if n > best_n:
            best_i, best_n = i, n
    return " ".join(words[best_i:best_i + size])


# ---------------------------------------------------------------- real engine
def _call_real(question: str, threshold: float, model: str | None, safety: bool, only_doc: str | None = None) -> dict:
    import answer as engine  # Shreyas
    if config is not None:
        config.GATE_THRESHOLD = threshold
        if model:
            for key in ("LLM_MODEL", "MODEL"):
                if hasattr(config, key):
                    setattr(config, key, model)
    fn = engine.answer
    params = inspect.signature(fn).parameters
    kwargs = {}
    for name, value in (("threshold", threshold), ("gate_threshold", threshold),
                        ("model", model), ("safety", safety), ("safety_first", safety), ("only_doc", only_doc)):
        if name in params and value is not None:
            kwargs[name] = value
    return fn(question, **kwargs)


def _normalise(r) -> dict:
    if isinstance(r, str):
        r = {"answer": r}
    r = dict(r)
    hits = []
    for h in r.get("hits") or r.get("passages") or r.get("sources") or []:
        h = dict(h) if isinstance(h, dict) else {"text": str(h)}
        meta = h.get("metadata") or {}
        doc = h.get("doc") or h.get("source") or meta.get("doc") or meta.get("source") or "?"
        page = h.get("page") or meta.get("page") or 0
        hits.append({
            "doc": doc,
            "page": int(page) if str(page).isdigit() else page,
            "text": h.get("text") or h.get("document") or "",
            "score": float(h.get("score", h.get("similarity", 0.0)) or 0.0),
            "file": h.get("file") or doc_file(doc),
        })
    answer_text = r.get("answer") or r.get("text") or ""
    refused = bool(r.get("refused", answer_text.strip().lower().startswith("not in the library")))
    return {"answer": answer_text, "refused": refused, "hits": hits,
            "best": r.get("best", hits[0]["score"] if hits else 0.0),
            "confidence": r.get("confidence"), "model": r.get("model"), "tokens": r.get("tokens", 0),
            "timing": r.get("timing") or {}, "gated": bool(r.get("gated"))}


# ---------------------------------------------------------------- public API
def ask(question: str, threshold: float | None = None, model: str | None = None,
        safety: bool = False, only_doc: str | None = None) -> dict:
    """Returns answer, refused, hits, best, confidence, conflict, citations, seconds, engine."""
    threshold = DEFAULT_THRESHOLD if threshold is None else threshold
    t0 = time.time()
    engine = "stand-in"
    if fake_mode():
        r = _fake_answer(question, min(threshold, 0.5))
    else:
        try:
            r = _call_real(question, threshold, model, safety, only_doc)
            engine = "answer.py"
        except ImportError:
            r = _fake_answer(question, min(threshold, 0.5))
    r = _normalise(r)
    r["engine"] = engine
    if safety and not r["refused"] and any(w in question.lower() for w in SAFETY_WORDS) \
            and SAFETY_LINE.lower()[:20] not in r["answer"].lower():
        r["answer"] = r["answer"].rstrip() + "\n\n" + SAFETY_LINE
    r["confidence"] = r.get("confidence") or confidence(r)
    r["conflict"] = None if r["refused"] else conflict(r["hits"])
    r["citations"] = citations(r["answer"])
    r["seconds"] = round(time.time() - t0, 2)
    return r


CITE_RE = re.compile(r"\[([^\[\]]+?),\s*p\.?\s*(\d+)\]")


def citations(text: str) -> list[tuple[str, int]]:
    return [(d.strip(), int(p)) for d, p in CITE_RE.findall(text or "")]


def confidence(r: dict) -> str:
    if r.get("refused"):
        return "red"
    best = r.get("best") or 0.0
    if fake_mode() or r.get("engine") == "stand-in":
        return "green" if best >= 0.6 else "amber"
    return "green" if best >= GREEN_AT else "amber"


def conflict(hits: list[dict], min_score: float = 0.45):
    """Two entries (Svalbard, Antarctica) when strong passages come from both, else None."""
    try:
        import conflict as c  # Shreyas
        return c.check(hits)
    except Exception:  # noqa: BLE001
        pass
    strong = [h for h in hits if h["score"] >= min_score or fake_mode()]
    sv = next((h for h in strong if h["doc"] in SVALBARD), None)
    an = next((h for h in strong if h["doc"] in ANTARCTIC), None)
    return [sv, an] if sv and an else None


def page_image(file: str, page: int, snippet: str, zoom: float = 1.5) -> bytes | None:
    """PNG of one PDF page with the passage highlighted in yellow."""
    try:
        import highlight  # Ashwathi
        for name in ("render", "highlight_page", "page_png"):
            if hasattr(highlight, name):
                return getattr(highlight, name)(file, page, snippet)
    except Exception:  # noqa: BLE001
        pass
    try:
        import pymupdf as fitz
    except Exception:  # noqa: BLE001
        return None
    if not file or not os.path.exists(file):
        return None
    with fitz.open(file) as pdf:
        if not 1 <= page <= len(pdf):
            return None
        pg = pdf[page - 1]
        words = snippet.split()
        for n in (12, 8, 5, 3):
            found = False
            for i in range(0, max(1, len(words) - n + 1), n):
                for rect in pg.search_for(" ".join(words[i:i + n])):
                    pg.add_highlight_annot(rect)
                    found = True
            if found:
                break
        return pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).tobytes("png")


# ---------------------------------------------------------------- UI helpers
# Jurisdiction / topic tag per document (shown on sources and in the sidebar).
DOC_TAGS = {
    "Antarctic Treaty 1959": "Antarctic Treaty",
    "Madrid Protocol 1991": "Antarctic Treaty",
    "Svalbard Treaty 1920": "Norway / Svalbard",
    "Svalbard Environmental Protection Act 2001": "Norway / Svalbard",
    "RGS Polar Expeditions Manual": "Field safety",
    "Honda EU2200i Manual": "Equipment",
    "UNIS Safety Instruction 2018": "Field safety",
    "Aarhus Arctic Fieldwork Guide": "Field safety",
    "USAP Peninsula Field Manual 2026": "Field safety",
    "UNIS Polar Bear Safety 2023": "Field safety",
    "Svalbard Firearms Guidelines": "Norway / Svalbard",
    "Antarctic Visitor Guidelines": "Antarctic Treaty",
    "ATCM Visitor Guidelines 2011": "Antarctic Treaty",
}


def doc_tag(label: str) -> str:
    return DOC_TAGS.get(label, "Library")


def loaded_docs() -> list[dict]:
    """Every PDF in library/, with its label, tag and page count."""
    out = []
    for path in _lib_files():
        label = _label(os.path.basename(path))
        if is_text_file(path):
            try:
                n = len(open(path, encoding="utf-8", errors="replace").read().splitlines())
            except OSError:
                n = 0
            out.append({"file": path, "label": label, "pages": n, "lines": n,
                        "tag": "Code" if os.path.splitext(path)[1].lower() not in (".txt", ".md", ".csv", ".log", ".rst") else "Text"})
            continue
        pages = sum(1 for p in _load_pages() if p["file"] == path)
        out.append({"file": path, "label": label, "tag": doc_tag(label), "pages": pages})
    return out


def remove_doc(path: str) -> str:
    """Moves a PDF out of library/ into library/_removed/ (not a hard delete). Re-run ingest after."""
    global _PAGES, _VOCAB
    dest_dir = os.path.join(LIBRARY, "_removed")
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, os.path.basename(path))
    os.replace(path, dest)
    _PAGES, _VOCAB = None, None
    try:
        sync_library()          # drops the removed PDF's passages from the index
    except Exception:  # noqa: BLE001
        pass
    return dest


_VOCAB: set[str] | None = None


def vocabulary() -> set[str]:
    global _VOCAB
    if _VOCAB is None:
        _VOCAB = set()
        for p in _load_pages():
            _VOCAB |= {w for w in p["words"] if len(w) >= 4 and w.isalpha()}
    return _VOCAB


def did_you_mean(question: str) -> str | None:
    """Respells unknown words with the closest technical term in the library, else None."""
    import difflib
    vocab = vocabulary()
    if not vocab or len(question.split()) > 30:   # long messages: too slow and too risky to respell
        return None
    changed = False
    out = []
    for tok in re.findall(r"\w+|\W+", question):
        low = tok.lower()
        if tok.isalpha() and tok[0].islower() and len(low) >= 5 and low not in vocab and low not in _STOP:  # names (Troll) stay
            m = difflib.get_close_matches(low, vocab, n=1, cutoff=0.88)
            if m and m[0] != low:
                tok = m[0].capitalize() if tok[0].isupper() else m[0]
                changed = True
        out.append(tok)
    fixed = "".join(out)
    return fixed if changed and fixed.lower() != question.lower() else None


# ---------------------------------------------------------------- library changes (auto-index)
def _forget_index() -> None:
    """New or removed PDFs: drop the cached pages, vocabulary and the engine's in-memory index."""
    global _PAGES, _VOCAB
    _PAGES, _VOCAB = None, None
    try:
        import answer
        answer._store = None
    except Exception:  # noqa: BLE001
        pass
    try:
        import agent
        agent.clear_cache()
    except Exception:  # noqa: BLE001
        pass


UPLOAD_TYPES = ["pdf", "c", "h", "cpp", "cc", "hpp", "py", "js", "ts", "java", "go", "rs", "cs", "sh", "rb", "php",
                "kt", "swift", "sql", "html", "css", "json", "yaml", "yml", "toml", "ini", "txt", "md", "csv", "log", "rst"]


def _lib_files() -> list[str]:
    import ingest
    return sorted(str(p) for p in ingest.library_files().values())


def is_text_file(path: str) -> bool:
    return not str(path).lower().endswith(".pdf")


def add_pdf(name: str, data: bytes) -> tuple[str, str]:
    """Saves an uploaded PDF, code or text file into library/ and indexes it straight away. Returns (path, message)."""
    base = re.sub(r"[^A-Za-z0-9_.-]+", "_", os.path.basename(name)).strip("._") or "document.pdf"
    ext = os.path.splitext(base)[1].lower().lstrip(".")
    if ext not in UPLOAD_TYPES:
        base += ".pdf"
        ext = "pdf"
    if ext == "pdf" and not data.startswith(b"%PDF"):
        raise ValueError(f"{name} is not a PDF file.")
    if ext != "pdf":
        if b"\x00" in data[:4096]:
            raise ValueError(f"{name} looks like a binary file, not text or code.")
        if len(data) > 2_000_000:
            raise ValueError(f"{name} is over 2 MB; upload a smaller text or code file.")
    os.makedirs(LIBRARY, exist_ok=True)
    path = os.path.join(LIBRARY, base)
    with open(path, "wb") as f:
        f.write(data)
    done = sync_library([base])
    if done and done[0][1]:
        return path, f"Added {done[0][0]}: {done[0][1]} passages indexed."
    return path, f"Saved {base}, but it has no readable text (a scan or an empty file?), so it cannot be searched."


def sync_library(only: list[str] | None = None) -> list[tuple[str, int]]:
    """Indexes PDFs in library/ that the index does not have yet. Cheap when nothing changed."""
    if fake_mode():
        _forget_index()
        return []
    import ingest
    done = ingest.sync(only)
    gone = False
    try:
        import answer
        if answer._store is not None:
            have = {m["file"] for m in answer._store["metas"]}
            gone = have != {os.path.basename(p) for p in _lib_files()}
    except Exception:  # noqa: BLE001
        pass
    if done or gone:
        _forget_index()
    return done


def reindex() -> tuple[bool, str]:
    """Sidebar button: index anything new. Returns (ok, message)."""
    try:
        done = sync_library()
    except Exception as e:  # noqa: BLE001
        return False, f"Indexing failed: {e}"
    if not done:
        return True, "The index already has every PDF in the library."
    return True, "\n".join(f"{label}: {n} passages" for label, n in done)


def system_status() -> dict:
    """What the local stack is doing right now: chat model, where it runs, embedder, index size."""
    out = {"model": MODELS[0] if MODELS else "?", "processor": "idle", "embed": getattr(config, "EMBED_MODEL", "?"),
           "passages": 0, "ollama": False}
    try:
        from llm_backend import ollama as _ol
        ps = _ol.ps()
        out["ollama"] = True
        for m in (ps.get("models") if isinstance(ps, dict) else getattr(ps, "models", [])) or []:
            g = (lambda k: m.get(k) if isinstance(m, dict) else getattr(m, k, None))
            name = g("name") or g("model") or ""
            if "embed" in name:
                continue
            size, vram = g("size") or 0, g("size_vram") or 0
            out["processor"] = "GPU" if size and vram >= size * 0.9 else ("GPU + CPU" if vram else "CPU")
    except Exception:  # noqa: BLE001  Ollama not running
        pass
    try:
        import answer as engine
        out["passages"] = len(engine.store()["texts"])
    except Exception:  # noqa: BLE001
        pass
    return out
