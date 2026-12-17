"""Answer engine: retrieve -> gate -> cited prompt -> local LLM.
Owner: P Shreyas (B).   Quick test:  python answer.py "Is mining allowed in Antarctica?"
"""
import sys
import time

import chromadb
from llm_backend import ollama

import config

_col = None

SYSTEM = (
    "You are Fieldbook, an assistant for polar field teams. Answer ONLY from the numbered passages. "
    "End every sentence with its source tag exactly as given, like [Antarctic Treaty 1959, p.3]. "
    "If the passages do not contain the answer, reply exactly: Not in the library. "
    "Never mix rules from different documents into one rule: if two documents differ, state each separately "
    "with its own tag. Keep the answer under 120 words."
)


def collection():
    global _col
    if _col is None:
        client = chromadb.PersistentClient(path=str(config.INDEX_DIR))
        _col = client.get_collection(config.COLLECTION)
    return _col


def retrieve(question, k=config.TOP_K):
    q = ollama.embed(model=config.EMBED_MODEL, input=["search_query: " + question])["embeddings"][0]
    res = collection().query(query_embeddings=[q], n_results=k)
    hits = []
    for text, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
        hits.append({"text": text, "doc": meta["doc"], "file": meta["file"],
                     "page": int(meta["page"]), "score": round(1 - dist, 3)})   # cosine similarity
    return hits


def confidence(best):
    if best >= config.GREEN_AT:
        return "green"
    if best >= config.GATE_THRESHOLD:
        return "amber"
    return "red"


def is_safety(question):
    q = question.lower()
    return any(w in q for w in config.SAFETY_WORDS)


def tag(h):
    return f"[{h['doc']}, p.{h['page']}]"


def answer(question, model=None, threshold=None, use_gate=True):
    t0 = time.time()
    model = model or config.LLM_MODEL
    threshold = config.GATE_THRESHOLD if threshold is None else threshold
    hits = retrieve(question)
    best = hits[0]["score"] if hits else 0.0
    out = {"question": question, "hits": hits, "best": best, "safety": is_safety(question),
           "confidence": confidence(best), "refused": False, "tokens": 0}

    # The gate runs BEFORE the model: weak evidence never reaches the LLM.
    if use_gate and best < threshold:
        out.update(answer=config.REFUSAL, refused=True, confidence="red", seconds=round(time.time() - t0, 2))
        return out

    passages = hits[:config.SEND_K]
    context = "\n\n".join(f"Passage {i + 1} {tag(h)}:\n{h['text']}" for i, h in enumerate(passages))
    user = f"Passages:\n{context}\n\nQuestion: {question}"
    if out["safety"]:
        user += "\nThis is a safety question: list the manual's emergency steps first, in order."
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
    opts = {"num_ctx": config.NUM_CTX, "temperature": config.TEMPERATURE}
    try:
        resp = ollama.chat(model=model, messages=msgs, options=opts)
    except Exception as e:  # model not pulled -> fall back instead of crashing the UI
        if model == config.FALLBACK_MODEL or "not found" not in str(e).lower():
            raise
        model = config.FALLBACK_MODEL
        resp = ollama.chat(model=model, messages=msgs, options=opts)
    out["model"] = model
    text = resp["message"]["content"].strip()
    if config.REFUSAL.lower().rstrip(".") in text.lower():
        out["refused"] = True
        text = config.REFUSAL
    elif out["safety"]:
        text += "\n\n" + config.SAFETY_NOTE
    out.update(answer=text, tokens=resp.get("eval_count", 0), seconds=round(time.time() - t0, 2))
    return out


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "Is mineral mining allowed in Antarctica?"
    r = answer(q)
    print(f"[{r['confidence']}] best={r['best']}  {r['seconds']}s")
    print(r["answer"])
    for h in r["hits"]:
        print(f"  {h['score']:.3f} {tag(h)}")
