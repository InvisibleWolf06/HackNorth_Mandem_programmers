"""web.py: the online half of Fieldbook's hybrid mode.  Owner: P Shreyas (B).

When the laptop has internet, questions the offline library can't answer are looked up on the web (Wikipedia's
public API: no key, no account) and answered by the same local model from those pages only, each sentence cited
[W1], [W2]... Web answers are always labelled as web sources and never mixed with library citations.
Offline, or on any error or timeout, everything here returns None and Fieldbook carries on offline.
Switch it off with FIELDBOOK_ONLINE=0 (config.ONLINE_AGENT) or the sidebar toggle.
"""
from __future__ import annotations

import re
import socket
import time

import config

HEADERS = {"User-Agent": "Fieldbook/1.0 (offline-first field assistant; hybrid web lookup)"}
API = "https://en.wikipedia.org/w/api.php"
_ONLINE = {"at": 0.0, "ok": False}


def online(max_age: float = 5.0) -> bool:
    """Is there internet right now? Checked at most every few seconds, with a short timeout."""
    if not config.ONLINE_AGENT:
        return False
    if time.time() - _ONLINE["at"] > max_age:
        try:
            socket.create_connection(("1.1.1.1", 53), timeout=1.0).close()
            ok = True
        except OSError:
            ok = False
        _ONLINE.update(at=time.time(), ok=ok)
    return _ONLINE["ok"]


def _clean(s: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", "", s or "").split())


def search(question: str, n: int = 3, timeout: float = 4.0) -> list[dict] | None:
    """Top web pages for the question: [{"title", "url", "text"}], or None if offline / failed."""
    if not online():
        return None
    try:
        import requests
        q = re.sub(r"[?!.]+$", "", question)
        hits = requests.get(API, params={"action": "query", "list": "search", "srsearch": q, "srlimit": n,
                                         "format": "json"}, headers=HEADERS, timeout=timeout).json()
        titles = [h["title"] for h in hits.get("query", {}).get("search", [])][:n]
        if not titles:
            return []
        pages = requests.get(API, params={"action": "query", "prop": "extracts", "explaintext": 1, "exintro": 1,
                                          "titles": "|".join(titles), "format": "json", "redirects": 1},
                             headers=HEADERS, timeout=timeout).json()
        by_title = {p.get("title"): p.get("extract", "") for p in pages.get("query", {}).get("pages", {}).values()}
        out = []
        for t in titles:
            text = _clean(by_title.get(t, ""))
            if text:
                out.append({"title": t, "url": "https://en.wikipedia.org/wiki/" + t.replace(" ", "_"),
                            "text": " ".join(text.split()[:220])})
        return out
    except Exception:  # noqa: BLE001  any network trouble: behave as offline
        _ONLINE.update(at=time.time(), ok=False)
        return None


def answer(question: str, llm, model: str | None = None) -> dict | None:
    """Answer from the web with [W#] citations. llm(prompt, model, **opts) is agent._llm.
    Returns {"answer", "sources", "refused", "seconds"} or None when the web isn't usable."""
    t0 = time.time()
    pages = search(question)
    if pages is None:
        return None
    if not pages:
        return {"answer": "I couldn't find this on the web either.", "sources": [], "refused": True,
                "seconds": round(time.time() - t0, 2)}
    ctx = "\n\n".join(f"[W{i}] {p['title']}: {p['text']}" for i, p in enumerate(pages, 1))
    try:
        text = llm("You are answering from web pages, not from your memory.\n\n" + ctx +
                   "\n\nQuestion: " + question +
                   "\n\nAnswer in 2 to 4 short sentences using ONLY these pages. End every sentence with the tag of the "
                   "page it comes from, like [W1]. If the pages don't answer the question, reply exactly: "
                   "Not found on the web.", model, num_predict=220)
    except Exception:  # noqa: BLE001
        return None
    refused = "not found on the web" in text.lower() or not re.search(r"\[W\d\]", text)
    used = sorted({int(n) for n in re.findall(r"\[W(\d)\]", text) if 1 <= int(n) <= len(pages)})
    return {"answer": text if not refused else "I couldn't find a clear answer on the web either.",
            "sources": pages, "used": used, "refused": refused, "seconds": round(time.time() - t0, 2)}
