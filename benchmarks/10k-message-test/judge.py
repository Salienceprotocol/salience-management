"""Blind judge for the 40 fact questions. Claude Opus grades each answer on its own, without knowing which strategy wrote
it, against the facts in force at that point of the chat (and the old values that were replaced).
Usage: python judge.py --tag=-10k --arms recent summary salience        (answers from runs/<arm>.jsonl)
       python judge.py --tag=-mine --arms vector=vector.jsonl            (name=file to pick a file)
Each answer is graded --votes times (default 3) and the majority counts: correct if most votes say correct, a fact
present if most votes find it. One vote can flip a borderline answer; three make the score steadier.
Results: runs/judge<tag>.jsonl (resumable) and the table on stdout."""
import argparse, json, os, random
from common import HERE, ask_json


def judge_prompt(task, chk, answer):
    """The grading prompt: the question, the facts in force, the outdated values, the answer."""
    facts = "\n".join(f"{i + 1}. {k}" for i, k in enumerate(chk["must"]))
    old = "\n".join(f"- {k.replace('stale: ', '')}" for k in chk["must_not"]) or "- (none listed)"
    prompt = (f"A project assistant was asked, deep into a long project chat:\n{task}\n\n"
              f"The correct answer must state these facts (current values; paraphrase is fine):\n{facts}\n\n"
              f"These values were replaced earlier in the chat and are now OUTDATED:\n{old}\n\n"
              f"=== Answer ===\n{answer}\n\n"
              "Grade strictly. A fact counts as present only if the answer states it correctly as current. Stating an outdated "
              "value as current is an error; mentioning it only as history (\"changed from X\") is fine. Also list any other "
              "claim in the answer that contradicts the facts above, or that says the information is unknown/absent.\n"
              'JSON: {"present": [fact numbers], "missing": [fact numbers], "outdated_as_current": ["..."], '
              '"other_errors": ["..."], "correct": true|false}  (correct = all facts present and no errors)')
    return prompt


def majority(votes, n_facts):
    """One verdict from several: correct if most votes say so; a fact present if most votes find it; the outdated
    and other errors of the median vote (by number of errors)."""
    if len(votes) == 1:
        return votes[0]
    need = len(votes) // 2 + 1
    ok = sum(1 for v in votes if v.get("correct")) >= need
    present = [i for i in range(1, n_facts + 1) if sum(1 for v in votes if i in (v.get("present") or [])) >= need]
    errs = sorted(votes, key=lambda v: len(v.get("outdated_as_current") or []) + len(v.get("other_errors") or []))[len(votes) // 2]
    return {"present": present, "missing": [i for i in range(1, n_facts + 1) if i not in present],
            "outdated_as_current": errs.get("outdated_as_current") or [], "other_errors": errs.get("other_errors") or [],
            "correct": ok, "agreement": f"{sum(1 for v in votes if bool(v.get('correct')) == ok)}/{len(votes)}"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="-10k")
    ap.add_argument("--script", default="chat-10k.json")
    ap.add_argument("--arms", nargs="+", default=["recent", "summary", "salience"])
    ap.add_argument("--model", default="opus")
    ap.add_argument("--votes", type=int, default=3, help="grade each answer this many times; the majority counts")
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
        prompt = judge_prompt(task, chk, replies[arm][t])
        votes, cost = [], 0.0
        for _ in range(a.votes):
            o, c = ask_json(prompt, a.model)
            votes.append(o); cost += c or 0
        obj = majority(votes, len(chk["must"]))
        rec = {"turn": t, "arm": arm, "answers": files[arm] or f"{arm}.jsonl", **obj, "votes": votes if a.votes > 1 else None,
               "judge_cost_usd": cost}
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        print(f"{t:5d} {arm:12s} correct={obj.get('correct')} missing={obj.get('missing')} outdated={obj.get('outdated_as_current')}", flush=True)
    os.system(f'python "{os.path.join(HERE, "score.py")}" --judge judge{a.tag}.jsonl --script {a.script}')


if __name__ == "__main__":
    main()
