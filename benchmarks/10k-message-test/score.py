"""Print the results table from the files in runs/ (no model calls, nothing to install).
  python score.py                       all judge files in runs/
  python score.py --judge judge-10k.jsonl
  python score.py --check-chat          check that your generated chats are the ones we tested"""
import argparse, glob, hashlib, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "runs")
PRICE_IN, PRICE_OUT = 2.0, 10.0      # USD per million tokens, Sonnet list price used in the report (no caching)
PRICES = {"gemini-2.5-flash": (0.30, 2.50), "gemini-cli:gemini-2.5-flash": (0.30, 2.50), "codex:gpt-6.3-astra": (0.0, 0.0), "deepseek-flash": (0.15, 0.60), "deepseek-v4-flash": (0.15, 0.60), "deepseek-v4-pro": (0.66, 1.98), "gpt-4.1": (2.0, 8.0), "gpt-4.1-mini": (0.40, 1.60)}   # list prices, no caching
CHATS = {"chat-10k.json": "20d1427e13eab3054a67e3530c3560f07415381e9b881ed436670386d5770f2e",
         "chat-10k-fresh.json": "0623553988c11bd003f6542b579bafe97aef76e5151dbb0dc827b860fff52799",
         "chat-100k.json": None}   # set after the 100K run


def canon(path):
    d = json.load(open(path, encoding="utf-8"))
    return hashlib.sha256(json.dumps(d, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def list_price(r):
    pin, pout = PRICES.get(r.get("model"), (PRICE_IN, PRICE_OUT))
    return (r.get("input_tokens", 0) * pin + r.get("output_tokens", 0) * pout) / 1e6


def load(fn):
    p = os.path.join(RUNS, fn)
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if os.path.exists(p) else []


def table(judge_file, script=None):
    rows = [json.loads(l) for l in open(os.path.join(RUNS, judge_file), encoding="utf-8") if l.strip()]
    print(f"\n{judge_file}\n| Strategy | Fully correct | Facts present | Outdated stated as current | Answer cost* | Upkeep cost* |")
    print("|---|---|---|---|---|---|")
    for arm in dict.fromkeys(r["arm"] for r in rows):
        r = [x for x in rows if x["arm"] == arm]
        tot = sum(len(x.get("present", [])) + len(x.get("missing", [])) for x in r)
        fn = r[0].get("answers", f"{arm}.jsonl")                 # the answer file the judge graded
        cost = sum(list_price(x) for x in load(fn) if x.get("kind") == "turn")
        up = sum(list_price(x) for x in load("summaries" + fn[len("summary"):])) if fn.startswith("summary") else 0
        print(f"| {arm} | {sum(1 for x in r if x.get('correct'))}/{len(r)} | {sum(len(x.get('present', [])) for x in r)}/{tot} | "
              f"{sum(len(x.get('outdated_as_current', [])) for x in r)} | ${cost:.2f} | ${up:.2f} |")
    kinds = (json.load(open(os.path.join(HERE, script), encoding="utf-8")).get("kinds") if script else None) or {}
    if kinds:                                  # the 100K test: results by kind of question
        names = list(dict.fromkeys(kinds.values()))
        print("\n| Strategy | " + " | ".join(f"{k} ({sum(1 for v in kinds.values() if v == k)})" for k in names) + " |")
        print("|---|" + "---|" * len(names))
        for arm in dict.fromkeys(r["arm"] for r in rows):
            r = [x for x in rows if x["arm"] == arm]
            cells = [sum(1 for x in r if x.get("correct") and kinds.get(str(x["turn"])) == k) for k in names]
            print(f"| {arm} | " + " | ".join(map(str, cells)) + " |")
    print(f"* list price from token counts (Sonnet ${PRICE_IN:g} in / ${PRICE_OUT:g} out per million tokens; other models: {PRICES}), no caching. "
          "Upkeep = the summary's own refresh calls.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge")
    ap.add_argument("--check-chat", action="store_true")
    ap.add_argument("--script", help="chat file, for results by kind of question (chat-100k.json)")
    ap.add_argument("--print-hashes", action="store_true")
    a = ap.parse_args()
    if a.check_chat or a.print_hashes:
        for name, want in CHATS.items():
            p = os.path.join(HERE, name)
            if not os.path.exists(p):
                print(f"{name}: not generated yet (python {'make_chat_fresh.py' if 'fresh' in name else 'make_chat.py'})"); continue
            if want is None:
                continue
            h = canon(p)
            print(f"{name}: {h}" if a.print_hashes else f"{name}: {'OK, same chat as tested' if h == want else 'DIFFERENT from the tested chat'}")
        return
    for f in [a.judge] if a.judge else sorted(os.path.basename(x) for x in glob.glob(os.path.join(RUNS, "judge*.jsonl"))):
        table(f, a.script)


if __name__ == "__main__":
    main()
