"""eval.py (Akhil): score the 25 questions in eval/questions.csv.

  python eval.py                       normal run with the gate
  python eval.py --no-gate --label "no gate"   "before" row for slide 8
  python eval.py --threshold 0.6 --label t0.60

Correct = did not refuse AND cited the gold document within 1 page of gold_page.
Refusal rows (expected = refuse) are correct only when the app refused.
Rows with an empty gold_page are skipped for answerable questions.
Writes eval/results.csv and appends one summary line to eval/scores.csv.
"""
import argparse
import csv
import datetime as dt
import os
import sys

import app_backend as fb

HERE = os.path.dirname(os.path.abspath(__file__))
QUESTIONS = os.path.join(HERE, "eval", "questions.csv")
RESULTS = os.path.join(HERE, "eval", "results.csv")
SCORES = os.path.join(HERE, "eval", "scores.csv")


def norm(s: str) -> str:
    return " ".join(str(s).lower().replace(",", " ").split())


def cited_pages(r: dict) -> list[tuple[str, int]]:
    """Citations in the answer text, else the top hit."""
    cites = fb.citations(r["answer"])
    if not cites and r["hits"]:
        h = r["hits"][0]
        if isinstance(h["page"], int):
            cites = [(h["doc"], h["page"])]
    return cites


def judge(row: dict, r: dict) -> tuple[str, str]:
    refuse_expected = row["expected"].strip().lower().startswith("refuse")
    cites = cited_pages(r)
    cited = "; ".join(f"{d} p.{p}" for d, p in cites)
    if refuse_expected:
        return ("CORRECT REFUSAL" if r["refused"] else "WRONG GUESS"), cited
    if r["refused"]:
        return "REFUSED", cited
    gold_docs = [norm(d) for d in row["gold_doc"].split("|") if d.strip()]
    gold_pages = [int(p) for p in str(row["gold_page"]).replace("|", ";").split(";") if p.strip().isdigit()]
    docs_ok = [(d, p) for d, p in cites if norm(d) in gold_docs]
    if not docs_ok:
        return "WRONG DOC", cited
    if any(abs(p - g) <= 1 for _, p in docs_ok for g in gold_pages):
        return "CORRECT", cited
    return "WRONG PAGE", cited


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-gate", action="store_true", help="never refuse (threshold -1)")
    ap.add_argument("--threshold", type=float, default=None)
    ap.add_argument("--label", default="")
    ap.add_argument("--model", default=None)
    ap.add_argument("--only", default="", help="comma-separated ids, e.g. 3,6,21")
    args = ap.parse_args()

    threshold = -1.0 if args.no_gate else args.threshold
    with open(QUESTIONS, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if args.only:
        keep = {x.strip() for x in args.only.split(",")}
        rows = [r for r in rows if r["id"] in keep]

    out, secs = [], []
    correct = answerable = ref_ok = ref_total = skipped = 0
    for row in rows:
        refuse_expected = row["expected"].strip().lower().startswith("refuse")
        if not refuse_expected and not str(row.get("gold_page", "")).strip():
            skipped += 1
            print(f"{row['id']:>3}  SKIP (no gold_page)  {row['question']}")
            continue
        r = fb.ask(row["question"], threshold=threshold, model=args.model)
        verdict, cited = judge(row, r)
        secs.append(r["seconds"])
        if refuse_expected:
            ref_total += 1
            ref_ok += verdict == "CORRECT REFUSAL"
        else:
            answerable += 1
            correct += verdict == "CORRECT"
        print(f"{row['id']:>3}  {verdict:<15} best={float(r['best'] or 0):.2f} "
              f"{r['seconds']:>5.1f}s  {row['question']}  -> {cited or '-'}")
        out.append({"id": row["id"], "question": row["question"], "expected": row["expected"],
                    "gold_doc": row["gold_doc"], "gold_page": row["gold_page"], "verdict": verdict,
                    "refused": r["refused"], "cited": cited, "best": round(float(r["best"] or 0), 3),
                    "seconds": r["seconds"], "answer": r["answer"].replace("\n", " ")[:500]})

    if out:
        with open(RESULTS, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
            w.writeheader()
            w.writerows(out)

    avg = round(sum(secs) / len(secs), 2) if secs else 0.0
    mode = "fake" if fb.fake_mode() else "real"
    label = args.label or ("no gate" if args.no_gate else f"gate {threshold if threshold is not None else fb.DEFAULT_THRESHOLD}")
    summary = {"time": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "label": label, "mode": mode,
               "correct": f"{correct}/{answerable}", "refusals": f"{ref_ok}/{ref_total}",
               "avg_seconds": avg, "max_seconds": max(secs) if secs else 0.0, "skipped": skipped}
    new = not os.path.exists(SCORES)
    with open(SCORES, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary.keys()))
        if new:
            w.writeheader()
        w.writerow(summary)

    print(f"\nCorrect {correct}/{answerable} · refusals {ref_ok}/{ref_total} · "
          f"avg {avg}s · skipped {skipped} · mode {mode} · label '{label}'")
    if mode == "fake":
        print("Test mode: these numbers are not real. Real scores come from Shreyas's laptop.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
