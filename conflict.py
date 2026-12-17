"""Conflict flag: when strong passages come from BOTH Svalbard and Antarctic documents,
show the two rules side by side instead of one merged rule.  Owner: P Shreyas (B).
Region comes from each chunk's metadata (ingest.py REGION); JURISDICTION is a fallback by label.
"""
JURISDICTION = {
    "Antarctic Treaty 1959": "Antarctica",
    "Madrid Protocol 1991": "Antarctica",
    "USAP Peninsula Field Manual 2026": "Antarctica",
    "Antarctic Visitor Guidelines": "Antarctica",
    "ATCM Visitor Guidelines 2011": "Antarctica",
    "Svalbard Treaty 1920": "Svalbard",
    "Svalbard Environmental Protection Act 2001": "Svalbard",
    "UNIS Safety Instruction 2018": "Svalbard",
    "UNIS Polar Bear Safety 2023": "Svalbard",
    "Svalbard Firearms Guidelines": "Svalbard",
}


def region(h):
    r = h.get("region")
    return r if r in ("Svalbard", "Antarctica") else JURISDICTION.get(h.get("doc"))


def check(hits, min_score=0.5):
    """Return [svalbard_hit, antarctic_hit] (best of each) if both have a strong passage, else None.
    app.py reads it as  sv, an = r["conflict"][0], r["conflict"][1]."""
    best = {}
    for h in hits:
        j = region(h)
        if j and h["score"] >= min_score and j not in best:
            best[j] = h
    if "Svalbard" in best and "Antarctica" in best:
        return [best["Svalbard"], best["Antarctica"]]
    return None
