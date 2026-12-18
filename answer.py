"""Answer engine: retrieve (dense + BM25) -> re-rank -> gate -> cited prompt -> local LLM.
Owner: P Shreyas (B).   Quick test:  python answer.py "Is mining allowed in Antarctica?"

answer(question, model=None, threshold=None, use_gate=True) returns a dict:
  answer (str with [Doc, p.N] tags), refused (bool), hits (top 5: doc, file, page, region, text, score),
  best, confidence (green/amber/red), safety (bool), tokens, seconds, model.
score = cosine similarity of the passage to the question (what the gate and the meter use).
"""
import os
import re
import sys
import time

import numpy as np

import config
from llm_backend import ollama

SYSTEM = (
    "You are Fieldbook, an offline assistant for polar field teams. Answer ONLY from the numbered passages below. "
    "Some passages may be code or text files the user added; for code, name the functions and explain what the lines do. "
    "End every sentence with the source tag of the passage it comes from, copied exactly, "
    "for example [Antarctic Treaty 1959, p.3]. Never invent a tag or a page. "
    "Start with the direct answer: for a yes/no question say yes or no; otherwise give the rule or the steps. "
    "Say no only if a passage prohibits it; if the passages only regulate it (rules, permits, taxes, conditions), "
    "the answer is yes, under those conditions. "
    "Then give the key condition or exception. Never mention passage numbers. "
    "Use every passage that answers the question, each with its own tag; when a treaty or law states the rule, "
    "cite that article. "
    "If two passages come from different places (for example Svalbard and Antarctica) and their rules differ, "
    "answer for each place separately, each with its own tag; never merge them into one rule. "
    "If the passages are about the topic but do not state the rule asked for, say so plainly and give what they do say; "
    "never infer or invent a rule. "
    "Be precise: never make a rule broader than the passage. If it only applies in some cases (near wildlife, without a "
    "permit, above a limit), say exactly that case instead of a flat yes or no. Quote numbers (distances, limits, "
    "temperatures) exactly as written. "
    "Only if none of the passages is about the question, reply exactly: Not in the library. "
    "Keep the answer under 120 words."
)

# ---------------------------------------------------------------- the index, held in memory
_store = None


def store():
    """Loads every chunk once: texts, metadata, normalised embeddings and a BM25 index."""
    global _store
    if _store is None:
        import chromadb
        col = chromadb.PersistentClient(path=str(config.INDEX_DIR)).get_collection(config.COLLECTION)
        data = col.get(include=["documents", "metadatas", "embeddings"])
        if not data["ids"]:
            raise RuntimeError("The index is empty. Run:  python ingest.py")
        emb = np.asarray(data["embeddings"], dtype=np.float32)
        emb /= np.linalg.norm(emb, axis=1, keepdims=True) + 1e-9
        bm25 = None
        if config.USE_HYBRID:
            try:
                from rank_bm25 import BM25Okapi
                bm25 = BM25Okapi([_tokens(t) for t in data["documents"]])
            except ImportError:
                pass
        _store = {"texts": data["documents"], "metas": data["metadatas"], "emb": emb, "bm25": bm25}
    return _store


_STOP = set("the a an of to in and or is are be for on at by with what how do does i can it as from that "
            "this which who when where why if my me we you any there their they should".split())


def _tokens(text):
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOP]


# ---------------------------------------------------------------- re-ranker (cross-encoder, local)
_reranker = None


def reranker():
    global _reranker
    if _reranker is None:
        try:
            from sentence_transformers import CrossEncoder
            try:   # offline first, so a Wi-Fi-off demo never waits on the network
                os.environ.setdefault("HF_HUB_OFFLINE", "1")
                _reranker = CrossEncoder(config.RERANK_MODEL, max_length=512)
            except Exception:  # noqa: BLE001  first run: download once
                os.environ["HF_HUB_OFFLINE"] = "0"
                _reranker = CrossEncoder(config.RERANK_MODEL, max_length=512)
        except Exception as e:  # noqa: BLE001  no model -> keep the dense order
            print(f"[answer] re-ranker unavailable ({e}); using dense order", file=sys.stderr)
            _reranker = False
    return _reranker


# ---------------------------------------------------------------- retrieval
def _embed_query(question):
    v = np.asarray(ollama.embed(model=config.EMBED_MODEL, input=["search_query: " + question])["embeddings"][0],
                   dtype=np.float32)
    return v / (np.linalg.norm(v) + 1e-9)


def _windows(text, size=150, step=100):
    words = text.split()
    return [" ".join(words[a:a + size]) for a in range(0, max(len(words) - size, 0) + 1, step)] or [text]


def expand(question):
    """Adds the documents' own words for a few terms (config.SYNONYMS), e.g. Svalbard -> Spitsbergen."""
    extra = [v for w, v in getattr(config, "SYNONYMS", {}).items()
             if w in question.lower() and v.lower() not in question.lower()]
    return question + (" (" + ", ".join(extra) + ")" if extra else "")


PLACE_WORDS = {"Svalbard": ("svalbard", "spitsbergen", "longyearbyen", "norway", "norwegian"),
               "Antarctica": ("antarctic", "antarctica", "madrid protocol")}


def regions_in(question):
    q = question.lower()
    return [p for p, words in PLACE_WORDS.items() if any(w in q for w in words)]


def retrieve(question, k=None):
    """Top-k passages, best first.
    Candidates = top dense (meaning) + top BM25 (exact words). A cross-encoder scores each one, and the
    final order fuses the three rankings (reciprocal rank fusion, weights in config.FUSION)."""
    k = k or config.TOP_K
    s = store()
    question = expand(question)
    cos = s["emb"] @ _embed_query(question)
    n = config.CANDIDATES
    dense = [int(i) for i in np.argsort(-cos)[:n]]
    ranks = [(config.FUSION[0], dense)]
    cand = list(dense)
    if s["bm25"] is not None:
        bm = s["bm25"].get_scores(_tokens(question))
        sparse = [int(i) for i in np.argsort(-bm)[:n] if bm[i] > 0]
        ranks.append((config.FUSION[1], sparse))
        cand = list(dict.fromkeys(dense + sparse))

    rr = {}
    if config.USE_RERANK and reranker():
        # score short windows of each chunk and keep the best: a clause at the end of a long
        # chunk would otherwise be cut off by the cross-encoder's length limit
        pairs, owner = [], []
        for i in cand:
            for w in _windows(s["texts"][i]):
                pairs.append((question, w))
                owner.append(i)
        scores = reranker().predict(pairs, batch_size=32)
        for i, sc in zip(owner, scores):
            rr[i] = max(rr.get(i, -1e9), float(sc))
        ranks.append((config.FUSION[2], sorted(cand, key=rr.get, reverse=True)))

    fused = {}
    for weight, lst in ranks:
        for pos, i in enumerate(lst):
            fused[i] = fused.get(i, 0.0) + weight / (60 + pos)
    # primary sources first: a relevant treaty or law passage outranks a guide that paraphrases it
    for i in cand:
        if s["metas"][i]["doc"] in config.PRIMARY_DOCS and (not rr or rr[i] > 0):
            fused[i] = fused.get(i, 0.0) + config.PRIMARY_BOOST
    order = sorted(cand, key=lambda i: fused.get(i, 0.0), reverse=True)

    # two-place question (Svalbard AND Antarctica): take the best passages from each place,
    # so both rules reach the model and the conflict flag can show them side by side
    places = regions_in(question)
    if len(places) == 2:
        per = []
        for place in places:
            mine = [i for i in order if s["metas"][i].get("region") == place]
            if len(mine) < 2:   # widen past the candidate list
                mine += [int(i) for i in np.argsort(-cos) if s["metas"][int(i)].get("region") == place
                         and int(i) not in mine][:2]
            per.append(mine[:2])
        mixed = [i for pair in zip(*per) for i in pair]
        order = mixed + [i for i in order if i not in mixed]

    hits = []
    for i in order[:k]:
        m = s["metas"][i]
        h = {"text": s["texts"][i], "doc": m["doc"], "file": m["file"], "page": int(m["page"]),
             "region": m.get("region", "General"), "score": round(float(cos[i]), 3)}
        if rr:
            h["rerank"] = round(float(1 / (1 + np.exp(-rr[i]))), 3)   # 0-1 relevance from the cross-encoder
        hits.append(h)
    return hits


# ---------------------------------------------------------------- answer
def evidence(hits):
    """The number the gate and the meter use: best cosine among the passages sent to the model."""
    if not hits:
        return 0.0
    return max(h["score"] for h in hits[:config.SEND_K])


def confidence(best, threshold=None):
    threshold = config.GATE_THRESHOLD if threshold is None else threshold
    if best >= config.GREEN_AT:
        return "green"
    if best >= threshold:
        return "amber"
    return "red"


def is_safety(question):
    q = question.lower()
    return any(w in q for w in config.SAFETY_WORDS)


def tag(h):
    return f"[{h['doc']}, p.{h['page']}]"


def _rerank_gate(hits):
    """With the re-ranker on, also refuse when no passage is judged relevant at all."""
    rel = [h["rerank"] for h in hits if "rerank" in h]
    return bool(config.USE_RERANK and rel and max(rel) < config.RERANK_FLOOR)


def _clean_tags(text, passages):
    """Keep only tags that name a passage we sent; fix slips like '[Doc p.5]' or '[Doc, page 5]'."""
    valid = {(h["doc"], h["page"]) for h in passages}
    text = re.sub(r"\(([^()\[\]]+?),\s*(?:p\.|page)\s*(\d+)\)", r"[\1, p.\2]", text)      # (Doc, p.5) -> [Doc, p.5]
    text = re.sub(r"\b(?:according to |as stated in |in )?passage \d+,?\s*", "", text, flags=re.I)
    text = re.sub(r"\s*\[(?:p\.|page)\s*\d+\]", "", text)
    text = re.sub(r"(?im)^\s*(?:source tags?|sources?)\s*:.*$", "", text).strip()          # "Source tag: Doc, p.15" lines                               # bare [p.179] with no document
    text = re.sub(r"(\[[^\[\]]+, p\.\d+\])(\s*\1)+", r"\1", text)                     # same tag twice in a row
    text = re.sub(r"\[([^\[\]]+?),?\s*(?:p\.|page)\s*(\d+)\]", r"[\1, p.\2]", text)

    def fix(m):
        d, p = m.group(1).strip(), int(m.group(2))
        if (d, p) in valid:
            return f"[{d}, p.{p}]"
        same = [h for h in passages if h["doc"] == d]
        return tag(min(same, key=lambda h: abs(h["page"] - p))) if same else ""
    return re.sub(r"\[([^\[\]]+?), p\.(\d+)\]", fix, text)


TAG_RE = re.compile(r"\[[^\[\]]+?, p\.\d+\]")

_FORBID = re.compile(r"\b(prohibit\w*|forbid\w*|ban(ned|s)?|not (be )?(allowed|permitted)|(shall|may|must) not (?!exceed|be (less|more|greater|lower|higher))|"
                     r"no person|is not to|illegal|unlawful|never)\b", re.I)
_PLACE = {"svalbard", "antarctica", "antarctic", "arctic", "spitsbergen", "longyearbyen", "norway", "allowed",
          "permitted", "legal", "possible", "ok", "okay", "go", "do", "get", "use", "take", "make", "bring",
          "activities", "activity", "resource", "resources", "rules", "rule", "regulations"}


def _unsupported_no(text, question, passages):
    """True when the answer opens with a flat "No" but no passage has a sentence that both names what was asked
    about and forbids it, e.g. "Is mining allowed in Svalbard?" answered "No" from mining *regulations*."""
    if not re.match(r"\W*no\b", text, re.I):
        return False
    # only a plain yes/no question about one place: "rules for X" requests and Svalbard-vs-Antarctica questions
    # have answers that differ per place, where a single "yes" would be wrong
    if not re.match(r"\s*(is|are|can|may|do|does|am|should|could)\b", question, re.I) or len(regions_in(question)) > 1:
        return False
    keys = {w for w in _tokens(expand(question)) if w not in _PLACE and len(w) > 3}   # + the documents' own words
    if not keys:
        return False
    stems = {k[:5] for k in keys}
    for h in passages:
        for sent in re.split(r"(?<=[.;:])\s+", h["text"]):
            if _FORBID.search(sent) and any(w[:5] in stems for w in _tokens(sent)):
                return False
    return True


def attribute(text, passages, min_overlap=3):
    """Every claim gets a source: a sentence the model left untagged gets the tag of the passage
    that shares the most words with it (at least min_overlap content words)."""
    bags = [set(_tokens(h["text"])) for h in passages]
    out = []
    for line in text.split("\n"):
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", line)
        fixed = []
        for sent in parts:
            words = set(_tokens(TAG_RE.sub("", sent)))
            if TAG_RE.search(sent) or len(words) < 4:
                fixed.append(sent)
                continue
            best = max(range(len(passages)), key=lambda j: len(words & bags[j]))
            if len(words & bags[best]) >= min_overlap:
                t = tag(passages[best])
                sent = re.sub(r"([.!?]?)$", lambda m: f" {t}{m.group(1)}", sent.rstrip(), count=1)
            fixed.append(sent)
        out.append(" ".join(fixed))
    return "\n".join(out)


def retrieve_in(question, doc, k=None):
    """Like retrieve, but only passages of one document (a file the user is asking about)."""
    k = k or config.TOP_K
    s = store()
    cos = s["emb"] @ _embed_query(expand(question))
    idx = [int(i) for i in np.argsort(-cos) if s["metas"][int(i)]["doc"] == doc][:k]
    return [dict(s["metas"][i], text=s["texts"][i], score=round(float(cos[i]), 3)) for i in idx]


def answer(question, model=None, threshold=None, use_gate=True, only_doc=None):
    t0 = time.time()
    model = model or config.LLM_MODEL
    threshold = config.GATE_THRESHOLD if threshold is None else threshold
    if threshold < 0:            # eval.py --no-gate passes -1: no refusal gate at all
        use_gate = False
    hits = retrieve_in(question, only_doc) if only_doc else retrieve(question)
    if only_doc and hits:          # the user named this file: answer from it, the gate is not about topic here
        use_gate = use_gate and hits[0]["score"] < 0.35
    t_ret = time.time()
    best = evidence(hits)
    out = {"question": question, "hits": hits, "best": best, "safety": is_safety(question),
           "confidence": confidence(best, threshold), "refused": False, "tokens": 0, "model": model}

    # The gate runs BEFORE the model: weak evidence never reaches the LLM.
    if use_gate and (best < threshold or _rerank_gate(hits)):
        out.update(answer=config.REFUSAL, refused=True, confidence="red", seconds=round(time.time() - t0, 2),
                   timing={"retrieve": round(t_ret - t0, 2)}, gated=True)
        return out

    passages = hits[:config.SEND_K]
    context = "\n\n".join(f"Passage {i + 1} {tag(h)}:\n{h['text']}" for i, h in enumerate(passages))
    user = f"Passages:\n{context}\n\nQuestion: {question}"
    if out["safety"]:
        user += "\nThis is a safety question: list the manual's emergency steps first, as a numbered list, in order."
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
    opts = {"num_ctx": config.NUM_CTX, "temperature": config.TEMPERATURE, "num_predict": 420}
    try:
        resp = ollama.chat(model=model, messages=msgs, options=opts)
    except Exception as e:  # noqa: BLE001  model not pulled -> fall back instead of crashing the UI
        if model == config.FALLBACK_MODEL or "not found" not in str(e).lower():
            raise
        model = config.FALLBACK_MODEL
        resp = ollama.chat(model=model, messages=msgs, options=opts)
    out["model"] = model
    text = resp["message"]["content"].strip()
    if _unsupported_no(text, question, passages):
        # verify: a flat "No" must rest on a passage that forbids the thing asked about. If none does, the passages
        # only regulate it, so ask once more with that pointed out (small models read "regulations" as "banned").
        msgs.append({"role": "assistant", "content": text})
        msgs.append({"role": "user", "content": "Check your first sentence: none of the passages prohibits this; they "
                     "set rules or conditions for it. Answer again: say whether it is allowed and under which "
                     "rules, with the same kind of source tags."})
        try:
            text = ollama.chat(model=model, messages=msgs, options=opts)["message"]["content"].strip()
            out["rechecked"] = True
        except Exception:  # noqa: BLE001
            pass
        if _unsupported_no(text, question, passages):
            # still a "No" that no passage backs: replace that opening claim with what the passages do show
            rest = re.split(r"(?<=[.!?])\s+|(?<=\])\s+(?=[A-Z])", text, maxsplit=1)
            text = ("Yes, it is allowed under rules: none of these passages prohibits it; they set rules and conditions for it. "
                    + (rest[1] if len(rest) > 1 else ""))
            out["rechecked"] = True
    t_gen = time.time()
    said_refusal = config.REFUSAL.lower().rstrip(".") in text.lower()
    if said_refusal and (text.lower().startswith(config.REFUSAL.lower().rstrip(".")) or len(text) < 200):
        out.update(refused=True, confidence="red")
        text = config.REFUSAL
    else:
        text = attribute(_clean_tags(text, passages), passages)
        if not re.search(r"\[[^\[\]]+, p\.\d+\]", text):      # every answer carries at least one source
            text = text.rstrip() + " " + tag(passages[0])
        if out["safety"]:
            text += "\n\n" + config.SAFETY_NOTE
    out.update(answer=text, tokens=resp.get("eval_count", 0), seconds=round(time.time() - t0, 2),
               timing={"retrieve": round(t_ret - t0, 2), "generate": round(t_gen - t_ret, 2),
                       "verify": round(time.time() - t_gen, 2)})
    return out


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "Is mineral mining allowed in Antarctica?"
    r = answer(q)
    print(f"[{r['confidence']}] best={r['best']}  {r['seconds']}s  model={r['model']}")
    print(r["answer"])
    for h in r["hits"]:
        print(f"  cos={h['score']:.3f} rr={h.get('rerank', '-')} {tag(h)}")
