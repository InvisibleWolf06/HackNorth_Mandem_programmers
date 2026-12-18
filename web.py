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
    """Is there internet right now? Tries a few well-known hosts with a short timeout. A positive result is reused for
    a few seconds; a negative one only very briefly, so a single slow probe doesn't switch the app offline."""
    if not config.ONLINE_AGENT:
        return False
    age = time.time() - _ONLINE["at"]
    if age < (max_age if _ONLINE["ok"] else 1.5):
        return _ONLINE["ok"]
    ok = False
    for host, port in (("1.1.1.1", 53), ("8.8.8.8", 53), ("en.wikipedia.org", 443)):
        try:
            socket.create_connection((host, port), timeout=1.5).close()
            ok = True
            break
        except OSError:
            continue
    _ONLINE.update(at=time.time(), ok=ok)
    return ok


def _clean(s: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", "", s or "").split())


STOP = set("""a an the is are was were be been do does did who whom whose what which when where why how in on of for to
from by with at as and or than that this these those it its i me my we you your they their can could should would will
won win wins tell about please give list name current latest""".split())


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 1]


_SESSION = None
_CACHE: dict = {}


def _http(url: str, params: dict, timeout: float):
    """GET on a kept-alive connection, tried twice. Returns parsed JSON, or None on a rate limit / bad reply."""
    global _SESSION
    import requests
    if _SESSION is None:
        _SESSION = requests.Session()
        _SESSION.headers.update(HEADERS)
    for attempt in range(3):
        try:
            r = _SESSION.get(url, params=params, timeout=(3, timeout))
        except requests.exceptions.ConnectionError:
            raise
        except Exception:  # noqa: BLE001  read timeout: once more
            continue
        if r.status_code == 429:                # rate-limited: wait a moment, then give up on this source
            time.sleep(1.0 * (attempt + 1))
            continue
        try:
            return r.json()
        except ValueError:
            return None
    return None


def _wiki(query: str, n: int, timeout: float) -> list[tuple[str, str]]:
    """Wikipedia search + page intros in ONE request: [(title, text)] in search order."""
    key = ("w", query.lower())
    if key in _CACHE:
        return _CACHE[key]
    js = _http(API, {"action": "query", "generator": "search", "gsrsearch": query, "gsrlimit": n,
                     "prop": "extracts", "exintro": 1, "explaintext": 1, "exlimit": "max", "redirects": 1,
                     "format": "json"}, timeout) or {}
    pages = sorted(js.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    out = [(p["title"], _clean(p.get("extract", ""))) for p in pages if p.get("extract")]
    if out:
        _CACHE[key] = out
    return out


def _ddg(query: str, timeout: float) -> list[tuple[str, str, str]]:
    """DuckDuckGo instant answer (no key): [(title, url, text)] when it has an abstract or direct answer."""
    js = _http("https://api.duckduckgo.com/", {"q": query, "format": "json", "no_html": 1, "skip_disambig": 1},
               timeout) or {}
    out = []
    if js.get("Answer"):
        out.append((query, js.get("AbstractURL") or "https://duckduckgo.com/?q=" + query.replace(" ", "+"),
                    _clean(str(js["Answer"]))))
    if js.get("AbstractText"):
        out.append((js.get("Heading") or query, js.get("AbstractURL") or "https://duckduckgo.com",
                    _clean(js["AbstractText"])))
    return out


def search(question: str, n: int = 4, timeout: float = 12.0, llm=None, model: str | None = None) -> list[dict] | None:
    """Top web pages for the question: [{"title", "url", "text"}], or None if offline / failed.
    Tries the question as asked, then (only if needed) its keywords and a query written by the local model;
    falls back to DuckDuckGo's instant answers. Pages are ranked by how well they match the question's words and years."""
    if not online():
        return None
    try:
        q = re.sub(r"[?!.]+$", "", question).strip()
        want = set(_words(q))
        years = set(re.findall(r"\b(1[89]\d\d|20\d\d)\b", q))

        def score(i, t, text):
            tw, bw = set(_words(t)), set(_words(text[:1500]))
            sc = 3 * len(want & tw) + len(want & bw) - 0.2 * i - 1.5 * len(tw - want)   # extra title words: a side topic
            ty = set(re.findall(r"\b(1[89]\d\d|20\d\d)\b", t))
            if years:
                sc += 6 if years & ty else (-6 if ty else 0)
            return sc

        found: dict = {}
        def add(items):
            for i, (t, url, text) in enumerate(items):
                if t not in found and text:
                    found[t] = (score(i, t, text), url, text)

        def good():
            return any(v[0] >= 2 * max(1, len(want)) for v in found.values())

        tries = [q, " ".join(_words(q))]
        for k, qq in enumerate(dict.fromkeys(x for x in tries if x)):
            add([(t, "https://en.wikipedia.org/wiki/" + t.replace(" ", "_"), x) for t, x in _wiki(qq, n, timeout)])
        if not good() and llm is not None:
            try:
                lq = llm("Write the best Wikipedia search query (3 to 8 words, no quotes) to answer this question. "
                         "Use full names instead of abbreviations, and keep any year.\n\nQuestion: " + q +
                         "\n\nQuery:", model, num_predict=20)
                lq = lq.strip().strip('"').splitlines()[0][:80] if lq.strip() else ""
                if lq:
                    add([(t, "https://en.wikipedia.org/wiki/" + t.replace(" ", "_"), x) for t, x in _wiki(lq, n, timeout)])
            except Exception:  # noqa: BLE001
                pass
        if not good():
            add(_ddg(q, timeout))
        ranked = sorted(found.items(), key=lambda kv: -kv[1][0])
        on_topic = [kv for kv in ranked if want & set(_words(kv[0]))]
        ranked = (on_topic or ranked)[:n]         # drop pages whose title shares nothing with the question
        # the best page gets its whole intro (the key fact is often at its end, e.g. "the current holder is ...")
        return [{"title": t, "url": url, "text": " ".join(text.split()[:(480 if k == 0 else 170)])}
                for k, (t, (_, url, text)) in enumerate(ranked)]
    except Exception as e:  # noqa: BLE001  network trouble: offline for this question only
        import requests
        if isinstance(e, requests.exceptions.ConnectionError):
            _ONLINE.update(at=time.time(), ok=False)
        return None


def tidy(text: str, pages: list) -> str:
    """Clean a small model's web answer: fix slipped tags ([V1], [w 1], (W1), a bare "W1" -> [W1]), drop a page title
    echoed in front of a sentence ("Vellore Institute of Technology: ..."), drop sentences that repeat an earlier one,
    and put each sentence's tags at its end."""
    text = re.sub(r"[\[(]\s*[A-Za-z]{0,3}\s*(\d)\s*[\])]", r"[W\1]", text)
    text = re.sub(r"(^|(?<=[.!?]\s))W(\d)\b\s*", r"\1[W\2] ", text)
    for p in pages:
        text = re.sub(r"(?:(?<=^)|(?<=[.!?\]]\s))" + re.escape(p["title"]) + r"\s*:\s*", "", text)
    # sentences end at . ! ? after a lowercase letter, digit or bracket ("J. K. Rowling" stays whole)
    raw = re.split(r"(?<=[a-z0-9)\]%][.!?])\s+", text.strip())
    sents: list[list] = []           # [body, [tags]]
    for piece in raw:
        lead = re.match(r"^((?:\[W\d\]\s*)+)", piece)
        tags = re.findall(r"\[W\d\]", piece)
        body = re.sub(r"\s*\[W\d\]\s*", " ", piece).strip()
        if lead and sents and not sents[-1][1]:          # "...India. [W1] Next" : the tag closes the previous sentence
            lt = re.findall(r"\[W\d\]", lead.group(1))
            sents[-1][1] += lt
            tags = tags[len(lt):]
        if not re.search(r"[A-Za-z0-9]", body):
            if sents:
                sents[-1][1] += tags
            continue
        sents.append([body, tags])
    out, seen = [], []
    for body, tags in sents:
        k = " ".join(re.sub(r"[^a-z0-9 ]", "", body.lower()).split())
        if any(k in s_ or s_ in k for s_ in seen):
            continue
        seen.append(k)
        m = re.match(r"^(.*?)([.!?]*)$", body, re.S)
        tg = "".join(dict.fromkeys(tags))
        out.append(m.group(1).rstrip() + (" " + tg if tg else "") + (m.group(2) or "."))
    return " ".join(out).strip()


def answer(question: str, llm, model: str | None = None) -> dict | None:
    """Answer from the web with [W#] citations. llm(prompt, model, **opts) is agent._llm.
    Returns {"answer", "sources", "refused", "seconds"} or None when the web isn't usable."""
    t0 = time.time()
    pages = search(question, llm=llm, model=model)
    if pages is None:
        return None
    if not pages:
        return {"answer": "I couldn't find this on the web either.", "sources": [], "refused": True,
                "seconds": round(time.time() - t0, 2)}
    ctx = "\n\n".join(f"[W{i}] {p['title']}: {p['text']}" for i, p in enumerate(pages, 1))
    try:
        text = llm("You are answering from web pages, not from your memory.\n\n" + ctx +
                   "\n\nQuestion: " + question +
                   "\n\nAnswer in 2 to 4 short sentences using ONLY these pages. Put the direct answer first. End every sentence with the tag of the "
                   "page it comes from, like [W1]. If the pages don't answer the question, reply exactly: "
                   "Not found on the web.", model, num_predict=220)
    except Exception:  # noqa: BLE001
        return None
    for pg in pages[:3]:          # small models can be over-cautious with 4 pages: try one page at a time
        if "not found on the web" not in text.lower():
            break
        k = pages.index(pg) + 1
        try:
            text = llm(f"Page [W{k}] " + pg["title"] + ": " + pg["text"] + "\n\nQuestion: " + question +
                       f"\nIf this page answers the question, answer in one or two sentences ending with [W{k}]. "
                       "Otherwise reply exactly: Not found on the web.", model, num_predict=120)
        except Exception:  # noqa: BLE001
            break
    text = tidy(text, pages)
    refused = "not found on the web" in text.lower() or len(text.split()) < 3
    if not refused and not re.search(r"\[W\d\]", text):
        text = text.rstrip() + " [W1]"      # the model forgot the tag: it answered from the top page
    used = sorted({int(n) for n in re.findall(r"\[W(\d)\]", text) if 1 <= int(n) <= len(pages)})
    return {"answer": text if not refused else "I couldn't find a clear answer on the web either.",
            "sources": pages, "used": used, "refused": refused, "seconds": round(time.time() - t0, 2)}
