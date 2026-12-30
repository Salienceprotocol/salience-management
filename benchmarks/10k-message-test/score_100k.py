"""Results of the 100K test (runs/q100k.jsonl from run_100k.py). No model calls.
  python score_100k.py [--tag=-mine]
Prints, for each answer rule: fully correct, facts present, outdated values stated as current, judge agreement and
tokens per strategy; then results by kind of question; then which AI answered and judged how many questions."""
import argparse, json, os
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ARMS = ["recent", "summary", "vector", "salience", "salience-plus"]
NAMES = {"recent": "Newest 180K tokens only", "summary": "Running summary + newest messages", "vector": "Plain vector search (MiniLM), 50K",
         "salience": "Salience 0.2.2, 50K", "salience-plus": "Salience improved (meaning search + marked decisions)"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(os.path.join(HERE, "runs", f"q100k{a.tag}.jsonl"), encoding="utf-8") if l.strip()]
    n = len(rows)
    for rule, label in (("plain", "Answer rule as in the 10K test"), ("strict", "Strict answer rule")):
        print(f"\n### {label} ({n} questions)\n")
        print("| Strategy | Fully correct | Facts present | Outdated stated as current | Judges agreed 3/3 | Input tokens |")
        print("|---|---|---|---|---|---|")
        for arm in ARMS:
            v = [r["verdicts"][f"{arm}|{rule}"] for r in rows]
            facts = sum(len(x["present"]) + len(x["missing"]) for x in v)
            tin = sum(r["answers"][f"{arm}|{rule}"]["input_tokens"] for r in rows)
            agree = sum(1 for x in v if x.get("agreement", "3/3").startswith("3/"))
            print(f"| {NAMES[arm]} | **{sum(1 for x in v if x['correct'])}** / {n} | {sum(len(x['present']) for x in v)} / {facts} | "
                  f"{sum(len(x.get('outdated_as_current') or []) for x in v)} | {agree} / {n} | {tin / 1e6:.1f}M |")
        kinds = list(dict.fromkeys(r["kind"] for r in rows))
        print("\n| Strategy | " + " | ".join(f"{k} ({sum(1 for r in rows if r['kind'] == k)})" for k in kinds) + " |")
        print("|---|" + "---|" * len(kinds))
        for arm in ARMS:
            print(f"| {arm} | " + " | ".join(str(sum(1 for r in rows if r["kind"] == k and r["verdicts"][f"{arm}|{rule}"]["correct"])) for k in kinds) + " |")
    print("\nWho answered / judged:", dict(Counter(f"{r['answer_model']} / {r['judge_model']}" for r in rows)))
    print("Summary refreshes by:", dict(Counter(m for r in rows for m in r.get("summary_models") or [])))
    print("Judge cost (list price where known): $%.2f" % sum(r.get("judge_cost_usd") or 0 for r in rows))


if __name__ == "__main__":
    main()
