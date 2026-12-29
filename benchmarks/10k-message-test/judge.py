"""Blind judge for the 40 fact questions. Claude Opus grades each answer on its own, without knowing which strategy wrote
it, against the facts in force at that point of the chat (and the old values that were replaced).
Usage: python judge.py --tag=-10k --arms recent summary salience        (answers from runs/<arm>.jsonl)
       python judge.py --tag=-mine --arms vector=vector.jsonl            (name=file to pick a file)
Results: runs/judge<tag>.jsonl (resumable) and the table on stdout."""
import argparse, json, os, random
from common import HERE, ask_json


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="-10k")
    ap.add_argument("--script", default="chat-10k.json")
    ap.add_argument("--arms", nargs="+", default=["recent", "summary", "salience"])
    ap.add_argument("--model", default="opus")
    a = ap.parse_args()
    script = json.load(open(os.path.join(HERE, a.script), encoding="utf-8"))
    files = {x.split("=")[0]: (x.split("=", 1)[1] if "=" in x else None) for x in a.arms}
    replies = {}
    for arm, fn in files.items():
        rows = [json.loads(l) for l in open(os.path.join(HERE, "runs", fn or f"{arm}.jsonl"), encoding="utf-8")]
        replies[arm] = {r["turn"]: r["reply"] for r in rows if r["kind"] == "turn"}
    out = os.path.join(HERE, "runs", f"judge{a.tag}.jsonl")
    done = {(json.loads(l)["turn"], json.loads(l)["arm"]) for l in open(out, encoding="utf-8")} if os.path.exists(out) else set()
    jobs = [(int(t), arm) for t in script["checks"] for arm in files]
    random.Random(7).shuffle(jobs)  # mixed order, so the judge never sees one strategy's answers in a row
    for t, arm in jobs:
        if (t, arm) in done or t not in replies[arm]:
            continue
        chk = script["checks"][str(t)]
        task = next(x["text"] for x in script["turns"] if x["id"] == t)
        facts = "\n".join(f"{i + 1}. {k}" for i, k in enumerate(chk["must"]))
        old = "\n".join(f"- {k.replace('stale: ', '')}" for k in chk["must_not"]) or "- (none listed)"
        prompt = (f"A project assistant was asked, deep into a long project chat:\n{task}\n\n"
                  f"The correct answer must state these facts (current values; paraphrase is fine):\n{facts}\n\n"
                  f"These values were replaced earlier in the chat and are now OUTDATED:\n{old}\n\n"
                  f"=== Answer ===\n{replies[arm][t]}\n\n"
                  "Grade strictly. A fact counts as present only if the answer states it correctly as current. Stating an outdated "
                  "value as current is an error; mentioning it only as history (\"changed from X\") is fine. Also list any other "
                  "claim in the answer that contradicts the facts above, or that says the information is unknown/absent.\n"
                  'JSON: {"present": [fact numbers], "missing": [fact numbers], "outdated_as_current": ["..."], '
                  '"other_errors": ["..."], "correct": true|false}  (correct = all facts present and no errors)')
        obj, cost = ask_json(prompt, a.model)
        rec = {"turn": t, "arm": arm, "answers": files[arm] or f"{arm}.jsonl", **obj, "judge_cost_usd": cost}
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        print(f"{t:5d} {arm:12s} correct={obj.get('correct')} missing={obj.get('missing')} outdated={obj.get('outdated_as_current')}", flush=True)
    os.system(f'python "{os.path.join(HERE, "score.py")}" --judge judge{a.tag}.jsonl')


if __name__ == "__main__":
    main()
