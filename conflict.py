"""Conflict flag: when the top passages come from documents of DIFFERENT jurisdictions,
show them side by side instead of one merged rule.  Owner: P Shreyas (B).
"""
JURISDICTION = {
    "Antarctic Treaty 1959": "Antarctica",
    "Madrid Protocol 1991": "Antarctica",
    "Svalbard Treaty 1920": "Svalbard",
    "Svalbard Environmental Protection Act 2001": "Svalbard",
}


def check(hits, min_score=0.5):
    """Return [svalbard_hit, antarctic_hit] (best of each) if both have a strong passage, else None.
    app.py reads it as  sv, an = r["conflict"][0], r["conflict"][1]."""
    best = {}
    for h in hits:
        j = JURISDICTION.get(h["doc"])
        if j and h["score"] >= min_score and j not in best:
            best[j] = h
    if "Svalbard" in best and "Antarctica" in best:
        return [best["Svalbard"], best["Antarctica"]]
    return None
