"""See a memory's score change when you mark it (no model calls, no API key, about a minute).

Salience keeps a boost per item. mem.feedback(item_id, True) adds +0.1 (at most +0.3), mem.feedback(item_id, False)
takes 0.05 away (at least -0.3). The boost stays, so every later pick prefers what proved useful. This script loads
the 10K chat up to one question, finds the decision message that holds the current answer, and shows its salience,
rank and whether it was picked, before and after marking it.
  python improve_demo.py                              question 8750, the decision that added Raydium LaunchLab
  python improve_demo.py --question 6750 --find "Jupiter Perps"
"""
import argparse, json, os
from common import HERE, Salience, split_chunks

DECISION_REPLY = "Noted. I'll use this from now on"


def show(label, sel, target):
    allx = [s for s in sel.kept] + [s for s, _ in sel.dropped]
    ranked = sorted(allx, key=lambda s: -s.salience)
    s = next(x for x in allx if x.item.id == target.id)
    rank = 1 + [x.item.id for x in ranked].index(target.id)
    kept = target.id in sel.kept_ids()
    f = {k: round(v, 3) for k, v in s.factors.items() if isinstance(v, (int, float))}
    print(f"{label:22s} salience {s.salience:.3f}   rank {rank:5d} of {len(allx)}   picked: {'yes' if kept else 'no'}")
    print(f"{'':22s} factors {f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--question", type=int, default=8750)
    ap.add_argument("--find", default="Raydium LaunchLab", help="text of the decision to look for (newest match is used)")
    ap.add_argument("--script", default="chat-10k.json")
    a = ap.parse_args()
    path = os.path.join(HERE, a.script)
    if not os.path.exists(path):
        raise SystemExit(f"{a.script} is missing: run python make_chat.py first")
    chat = json.load(open(path, encoding="utf-8"))
    mem = Salience(budget_tokens=int(50_000 / 1.75)); mem.pin_last = 4      # the test's 50K-token budget
    target, question, decisions = None, None, []
    for t in chat["turns"]:
        if t.get("probe"):
            if t["id"] == a.question:
                question = t["text"]; break
            continue
        for role, text in (("user", t["text"]), ("assistant", t["reply"])):
            for ch in split_chunks(text, 350):
                it = mem.write(ch, role=role)
                if role == "user" and t["reply"].startswith(DECISION_REPLY):
                    decisions.append(it)
                    if a.find.lower() in ch.lower():
                        target = it
    if question is None or target is None:
        raise SystemExit("question or decision not found")
    print(f"Question at message {a.question}: {question}\nDecision: {target.text[:160]}\n")
    show("before marking", mem.select(question), target)
    for _ in range(3):                       # what a "remember this" click or an app rule does
        mem.feedback(target.id, True)
    show("after marking (+0.3)", mem.select(question), target)
    print(f"\n{len(decisions)} decisions were confirmed before this question. Marking them all is what --mark-decisions does in run_10k.py.")


if __name__ == "__main__":
    main()
