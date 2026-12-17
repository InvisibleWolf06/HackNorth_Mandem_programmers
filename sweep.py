"""sweep.py: fills the before/after table on slide 8 (Owner: P Shreyas).

Runs eval.py once per setting and writes eval/sweep.csv and eval/sweep.md.
  python sweep.py                      all rows below (about 10 minutes)
  python sweep.py --thresholds 0.5,0.55,0.6,0.65   also sweep the refusal gate

Rows:
  1. Plain LLM, no library          the model answers alone (it cannot cite pages)
  2. RAG, chunk 1000, no gate       dense search only, ~1000-token chunks
  3. RAG, chunk 500, no gate        dense search only, ~500-token chunks
  4. Chunk 500 + refusal gate       + the gate before the model (the shipped setting)
  5. + hybrid search + re-ranker    + BM25 keywords and a cross-encoder (tested, not shipped)
Wrong guess = answered an out-of-library question, or cited the wrong document or page.
"""
import argparse
import csv
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.join(HERE, "eval")
PY = sys.executable


def run_eval(label, env_extra, no_gate=False, threshold=None):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", **env_extra)
    cmd = [PY, "eval.py", "--label", label]
    if no_gate:
        cmd.append("--no-gate")
    if threshold is not None:
        cmd += ["--threshold", str(threshold)]
    t = time.time()
    subprocess.run(cmd, cwd=HERE, env=env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rows = list(csv.DictReader(open(os.path.join(EVAL, "results.csv"), encoding="utf-8")))
    return summarise(label, rows, time.time() - t)


def summarise(label, rows, secs):
    ans = [r for r in rows if r["expected"] == "answer"]
    ref = [r for r in rows if r["expected"] == "refuse"]
    wrong = sum(r["verdict"] in ("WRONG GUESS", "WRONG PAGE", "WRONG DOC") for r in rows)
    avg = sum(float(r["seconds"]) for r in rows) / max(len(rows), 1)
    out = {"setting": label, "correct": f"{sum(r['verdict'] == 'CORRECT' for r in ans)}/{len(ans)}",
           "refusals": f"{sum(r['verdict'] == 'CORRECT REFUSAL' for r in ref)}/{len(ref)}",
           "wrong_guesses": wrong, "avg_seconds": round(avg, 1)}
    print(f"{label:<34} correct {out['correct']:>6}  refusals {out['refusals']}  wrong {wrong:>2}  "
          f"avg {out['avg_seconds']} s   ({secs:.0f} s run)")
    return out


def plain_llm():
    """The model alone, no library: it cannot cite pages, so no answer counts as correct."""
    import config
    from llm_backend import ollama
    rows = []
    for q in csv.DictReader(open(os.path.join(EVAL, "questions.csv"), encoding="utf-8")):
        t = time.time()
        r = ollama.chat(model=config.LLM_MODEL, options={"temperature": 0},
                        messages=[{"role": "system", "content": "Answer briefly. If you do not know, say: I don't know."},
                                  {"role": "user", "content": q["question"]}])
        text = r["message"]["content"].lower()
        refused = "don't know" in text or "do not know" in text or "not able to" in text
        if q["expected"] == "refuse":
            verdict = "CORRECT REFUSAL" if refused else "WRONG GUESS"
        else:
            verdict = "REFUSED" if refused else "NO CITATION"
        rows.append({"expected": q["expected"], "verdict": verdict, "seconds": time.time() - t})
    return summarise("Plain LLM, no library", rows, sum(r["seconds"] for r in rows))


def ensure_index(collection, chunk_words, overlap):
    env = dict(os.environ, FIELDBOOK_COLLECTION=collection, FIELDBOOK_CHUNK_WORDS=str(chunk_words),
               FIELDBOOK_OVERLAP_WORDS=str(overlap))
    check = subprocess.run([PY, "-c", "import chromadb,config;print(chromadb.PersistentClient(path=str(config.INDEX_DIR))"
                            ".get_collection(config.COLLECTION).count())"], cwd=HERE, env=env,
                           capture_output=True, text=True)
    if check.returncode != 0 or not check.stdout.strip().isdigit() or int(check.stdout) == 0:
        print(f"Building index '{collection}' ({chunk_words}-word chunks)...")
        subprocess.run([PY, "ingest.py"], cwd=HERE, env=env, check=True, stdout=subprocess.DEVNULL)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--thresholds", default="", help="e.g. 0.5,0.55,0.6,0.65")
    ap.add_argument("--skip-plain", action="store_true")
    args = ap.parse_args()

    dense = {"FIELDBOOK_HYBRID": "0", "FIELDBOOK_RERANK": "0"}
    ensure_index("fieldbook_c1000", 760, 120)   # ~1000 tokens, ~160 overlap
    table = []
    if not args.skip_plain:
        table.append(plain_llm())
    table.append(run_eval("RAG, chunk 1000, no gate", dict(dense, FIELDBOOK_COLLECTION="fieldbook_c1000"), no_gate=True))
    table.append(run_eval("RAG, chunk 500, no gate", dense, no_gate=True))
    table.append(run_eval("Chunk 500 + refusal gate", dense))
    table.append(run_eval("+ hybrid search + re-ranker", {"FIELDBOOK_HYBRID": "1", "FIELDBOOK_RERANK": "1"}))
    for t in [float(x) for x in args.thresholds.split(",") if x.strip()]:
        table.append(run_eval(f"chunk 500 + gate {t:.2f}", dense, threshold=t))

    with open(os.path.join(EVAL, "sweep.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(table[0].keys()))
        w.writeheader()
        w.writerows(table)
    md = ["| Setting | Correct | Refusals | Wrong guesses | Avg s |", "| --- | --- | --- | --- | --- |"]
    md += [f"| {r['setting']} | {r['correct']} | {r['refusals']} | {r['wrong_guesses']} | {r['avg_seconds']} |"
           for r in table]
    open(os.path.join(EVAL, "sweep.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n" + "\n".join(md))
    # leave eval/results.csv showing the shipped setting
    run_eval("shipped", {})   # config.py defaults


if __name__ == "__main__":
    main()
