"""Answer quality on real chat sessions, graded blind.

For sampled prompts (with earlier details the real reply reused), a local model answers twice:
once from the keyword-search (BM25) context and once from the salience context, at the same
budget. A judge model sees the prompt, the real reply as reference, and the two answers as
"A" and "B" in random order (never which strategy made which), and picks the one that agrees
better with the reference on the specific facts, or a tie. Also records, per answer, the share
of the reference's specific details it repeats.

  python -m salience.bench.session_qa <transcript.jsonl> --n 40 --budget 4000 --host http://127.0.0.1:11435
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import time

from .. import chats as C
from ..score import score_items
from ..select import select
from .qa import OllamaChat, verdict

ANSWER_SYSTEM = ("You are a coding assistant continuing a long working session with a developer. "
                 "Use the session history provided to answer the developer's latest message. "
                 "Be specific and brief (at most 120 words). If the history does not contain what you need, say so.")
JUDGE_SYSTEM = ("You compare two answers with a reference answer. Think briefly, then end with a final line "
                "that is exactly 'Verdict: A', 'Verdict: B' or 'Verdict: TIE'.")


def _context(items, kept_ids):
    keep = set(kept_ids)
    lines = [f"{it.role}: {it.text}" for it in items if it.id in keep]
    return "\n\n".join(lines) or "(no history selected)"


def _bm25_ids(req, budget):
    return [it.id for it in C._bm25_kept(req, budget)]


def _sal_ids(req, budget):
    scored = score_items(req.items, req.task, now_turn=len(req.original_messages) - 1)
    return select(scored, budget).kept_ids()


def _judge_prompt(task, reference, a, b):
    return (f"Developer's message:\n{task[:2000]}\n\nReference answer (what was actually said):\n{reference[:3000]}\n\n"
            f"Answer A:\n{a}\n\nAnswer B:\n{b}\n\n"
            "Which answer agrees better with the reference on the specific facts, names, numbers and decisions? "
            "Ignore style and length.")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("transcript")
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--budget", type=int, default=4000)
    ap.add_argument("--model", default="qwen2.5-1.5b-instruct")
    ap.add_argument("--judge", default="qwen3:4b")
    ap.add_argument("--host", default="http://127.0.0.1:11435")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="results/session_qa.jsonl")
    a = ap.parse_args(argv)
    convs = C.load_path(a.transcript)
    cands = [(c, i) for c in convs for i in C._candidates(c, 4, 0)]
    rng = random.Random(a.seed)
    rng.shuffle(cands)
    llm = OllamaChat(model=a.model, host=a.host, num_ctx=a.budget + 3000)
    judge = OllamaChat(model=a.judge, host=a.host, num_ctx=8192)
    done = set()
    if os.path.exists(a.out):
        with open(a.out, encoding="utf-8") as fh:
            done = {json.loads(l)["id"] for l in fh}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    n, t0 = len(done), time.time()
    with open(a.out, "a", encoding="utf-8") as fh:
        for c, i in cands:
            if n >= a.n:
                break
            req, reply = C._build(c, i, 350)
            if not req.evidence or req.id in done:
                continue
            ans = {}
            for name, ids in (("bm25", _bm25_ids(req, a.budget)), ("salience", _sal_ids(req, a.budget))):
                prompt = f"Session history:\n\n{_context(req.items, ids)}\n\nDeveloper's latest message:\n{req.task[:3000]}"
                ans[name] = llm.complete(ANSWER_SYSTEM, [{"role": "user", "content": prompt}], max_tokens=220).text.strip()
            flip = rng.random() < 0.5
            first, second = ("salience", "bm25") if flip else ("bm25", "salience")
            out = judge.complete(JUDGE_SYSTEM, [{"role": "user", "content": _judge_prompt(req.task, reply, ans[first], ans[second])}], max_tokens=900).text
            v = (verdict(out) or "none").upper()
            pick = v if v in ("A", "B") else "TIE"
            winner = {"A": first, "B": second}.get(pick, "tie")
            row = {"id": req.id, "task": req.task[:300], "budget": a.budget, "terms": req.evidence, "winner": winner,
                   "order": [first, second], "judge_verdict": v,
                   "term_recall_answer": {k: C.term_recall(req.evidence, [v2]) for k, v2 in ans.items()},
                   "answers": ans, "reference": reply[:1500]}
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
            n += 1
            print(f"  {n}/{a.n} judged · {winner} ({time.time() - t0:.0f}s)", flush=True)
    with open(a.out, encoding="utf-8") as fh:
        rows = [json.loads(l) for l in fh]
    w = {k: sum(1 for r in rows if r["winner"] == k) for k in ("salience", "bm25", "tie")}
    print(f"{len(rows)} prompts · salience wins {w['salience']} · keyword wins {w['bm25']} · ties {w['tie']}")


if __name__ == "__main__":
    main()
