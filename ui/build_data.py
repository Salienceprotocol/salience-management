"""Build the data files the Replay explorer page loads.

  python ui/build_data.py examples/sample-report.json [results/longmemeval/dev-tier1/layer1_summary.json]

Writes ui/replay-explorer/report.json (a trimmed replay report) and, if given, bench.json.
The page also accepts an untrimmed `salience-replay run --json` file directly."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "replay-explorer")
ITEM_KEYS = ("id", "role", "kind", "tokens", "salience", "value", "decay", "confidence", "risk",
             "factors", "notes", "flags", "duplicate_of", "reason", "_text")


def r4(x):
    return round(x, 4) if isinstance(x, float) else x


def trim_item(it):
    out = {k: it.get(k) for k in ITEM_KEYS if k in it}
    out["factors"] = {k: r4(v) for k, v in (out.get("factors") or {}).items()}
    for k in ("salience", "value", "decay", "confidence", "risk"):
        out[k] = r4(out.get(k))
    t = out.get("_text") or ""
    out["_text"] = t if len(t) <= 1600 else t[:1600] + " …"
    return out


def main(report, bench=None):
    d = json.load(open(report, encoding="utf-8"))
    for r in d["results"]:
        r["kept"] = [trim_item(i) for i in r["kept"]]
        r["dropped"] = [trim_item(i) for i in r["dropped"]]
        r.pop("flags", None)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False, separators=(",", ":"))
    if bench:
        b = json.load(open(bench, encoding="utf-8"))
        with open(os.path.join(OUT, "bench.json"), "w", encoding="utf-8") as fh:
            json.dump(b, fh, ensure_ascii=False, separators=(",", ":"))
    for f in os.listdir(OUT):
        print(f, os.path.getsize(os.path.join(OUT, f)))


if __name__ == "__main__":
    main(*sys.argv[1:3])
