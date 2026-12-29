"""Compare strategies question by question, from the judge files in runs/ (no model calls).
  python compare.py                      vector vs Salience vs Salience improved vs summary
  python compare.py --arms vector salience"""
import argparse, glob, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "runs")


def verdicts():
    v = {}
    for p in glob.glob(os.path.join(RUNS, "judge*.jsonl")):
        for l in open(p, encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                v.setdefault(r["arm"], {})[r["turn"]] = r
    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", nargs="+", default=["vector", "salience", "salience-plus", "summary"])
    a = ap.parse_args()
    v = verdicts()
    arms = [x for x in a.arms if x in v]
    turns = sorted(set().union(*(v[x].keys() for x in arms)))
    print("| Message | " + " | ".join(arms) + " |\n|---|" + "---|" * len(arms))
    for t in turns:
        cells = [("Y" if v[x][t].get("correct") else "N") if t in v[x] else "–" for x in arms]
        if len(set(cells)) > 1:
            print(f"| {t} | " + " | ".join(cells) + " |")
    print("\n(only questions where the strategies differ)\n")
    for x in arms:
        r = list(v[x].values())
        out = sum(len(y.get("outdated_as_current", [])) for y in r)
        print(f"{x:15s} {sum(1 for y in r if y.get('correct'))}/{len(r)} correct, "
              f"{sum(len(y.get('present', [])) for y in r)} facts present, {out} outdated values stated as current")


if __name__ == "__main__":
    main()
