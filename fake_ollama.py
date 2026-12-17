"""Stand-in for Ollama, for laptops without models. Scores are NOT real: never tune or eval with it."""
import hashlib
import re

import numpy as np


def _vec(text):
    v = np.zeros(512)
    for w in re.findall(r"[a-z]{3,}", text.lower().split(":", 1)[-1]):
        v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 512] += 1
    n = np.linalg.norm(v)
    return (v / n if n else v).tolist()


def embed(model, input):
    return {"embeddings": [_vec(t) for t in input]}


def chat(model, messages, options=None):
    user = messages[-1]["content"]
    m = re.search(r"Passage 1 (\[[^\]]+\]):\n([^\n]{0,200})", user)
    text = f"(FAKE MODEL) {m.group(2).strip()}... {m.group(1)}" if m else "Not in the library."
    return {"message": {"content": text}, "eval_count": 0}
