"""Short-follow-up test set: prompts like "ok", "?", "go ahead with 3-6", "fix that", mined from real
chat and Claude Code transcripts. They refer to the previous reply but share almost no words with it,
so relevance-only selectors (keyword search, salience without pinning) can drop exactly the message
the user is pointing at.

For every short follow-up that has earlier history and a reply after it, each strategy selects history
under the same budget, and we measure:

  prev_kept    share of the previous assistant reply (by tokens) that made it into the context.
               "Missed" = 0. In agent transcripts the reply can be followed by that turn's tool output,
               so even most-recent-first can lose it.
  support      reply support: the specific details the real reply reused from earlier history, still present
               (the chats.py proxy). Only for follow-ups whose reply reused such details.

Strategies: recent, bm25, bm25_pin, salience, salience_pin (pin_last=4, at most 25% of the budget).
bm25_pin gets the same pinning rule so the comparison is fair.

  python -m salience.bench.followups dev.jsonl --split dev --out results/followups/dev.json
  python -m salience.bench.followups a.jsonl b.jsonl ... --split test --budget 8000 --out results/followups/test.json
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time

from .. import chats as C
from ..score import score_items
from ..select import recent, select
from ..text import content_words

TAGS = re.compile(r"<([a-z_-]+)[^>]*>.*?</\1>", re.S)
STRATS = ["recent", "bm25", "bm25_pin", "salience", "salience_pin"]


POINTERS = re.compile(r"(?i)(^\W*$|^\s*(ok|okay|yes|yep|no|go|continue|proceed|sure|fine|done|next|again|same|"
                      r"why|fix|try|retry|then)\b|\b(this|that|it|its|these|those|them|"
                      r"above|previous|last|both|all|option|step|point|ahead)\b|\d+\s*[-\u2013to&,]+\s*\d+|^\W*\d+\W*$)")


def is_followup(text: str, max_chars: int = 80, max_content_words: int = 5) -> bool:
    """Short AND pointing back (a pronoun, 'ok/go ahead', 'why?', or item numbers like '3-6')."""
    t = TAGS.sub("", text).strip()
    if not t or t.startswith("[tool") or t.startswith("<"):
        return False
    short = len(t) <= max_chars or (len(content_words(t)) <= max_content_words and len(t) <= 120)
    return short and bool(POINTERS.search(t))


def candidates(conv: dict, min_history: int = 6) -> list:
    msgs = conv["messages"]
    out = []
    for i in range(min_history, len(msgs) - 1):
        r, t, _ = msgs[i]
        if r != "user" or msgs[i + 1][0] != "assistant" or not is_followup(t):
            continue
        # the reply it answers: the last assistant text since the previous real prompt (in agent transcripts
        # the reply text often comes before that turn's tool calls, so it is not always msgs[i - 1])
        prev = None
        for j in range(i - 1, -1, -1):
            rj, tj, _ = msgs[j]
            if rj == "assistant":
                prev = j
                break
            if rj == "user" and TAGS.sub("", tj).strip():
                break
        if prev is not None:
            out.append((i, prev))
    return out


def pin_ids(items: list, budget: int, n: int = 4, share: float = 0.25) -> tuple:
    """Same rule as select(pin_last=...): newest n items, at most share of the budget."""
    pinned, used = [], 0
    for it in sorted(items, key=lambda x: x.turn, reverse=True)[:n]:
        if it.tokens > budget - used:
            continue
        if pinned and used + it.tokens > share * budget:
            break
        pinned.append(it)
        used += it.tokens
    return pinned, used


def bm25_fill(req_items, task, budget, exclude=()):
    from ..bm25 import BM25
    items = [it for it in req_items if it.id not in exclude]
    if not items:
        return []
    sc = BM25([it.text for it in items]).scores(task)
    out, used = [], 0
    for _, it in sorted(zip(sc, items), key=lambda p: -p[0]):
        if used + it.tokens <= budget:
            out.append(it)
            used += it.tokens
    return out


def evaluate(conv: dict, i: int, prev: int, budget: int, chunk_tokens: int = 350) -> dict:
    req, reply = C._build(conv, i, chunk_tokens)
    items = req.items
    scored = score_items(items, req.task, now_turn=i)   # also fills it.tokens
    prev_items = [it for it in items if it.turn == prev]
    prev_tok = sum(it.tokens for it in prev_items) or 1
    pinned, ptok = pin_ids(items, budget)
    pin_set = {it.id for it in pinned}
    kept = {
        "recent": recent(scored, budget).kept_ids(),
        "bm25": [it.id for it in bm25_fill(items, req.task, budget)],
        "bm25_pin": list(pin_set) + [it.id for it in bm25_fill(items, req.task, budget - ptok, pin_set)],
        "salience": select(scored, budget).kept_ids(),
        "salience_pin": select(scored, budget, pin_last=4).kept_ids(),
    }
    by_id = {it.id: it for it in items}
    row = {"conv": conv.get("title") or conv.get("id"), "i": i, "task": req.task[:200], "history_tokens": sum(it.tokens for it in items),
           "prev_tokens": prev_tok, "support_terms": req.evidence, "prev_kept": {}, "support": {}, "tokens": {}}
    for s, ids in kept.items():
        ids = set(ids)
        row["prev_kept"][s] = round(sum(it.tokens for it in prev_items if it.id in ids) / prev_tok, 4)
        row["support"][s] = C.term_recall(req.evidence, [req.task] + [by_id[k].text for k in ids])
        row["tokens"][s] = sum(by_id[k].tokens for k in ids)
    return row


def _boot(diffs, iters=4000, seed=0):
    rnd = random.Random(seed)
    n = len(diffs)
    means = sorted(sum(rnd.choices(diffs, k=n)) / n for _ in range(iters))
    return sum(diffs) / n, means[int(0.025 * iters)], means[int(0.975 * iters) - 1]


def summarize(rows: list) -> dict:
    out = {"n": len(rows), "strategies": {}, "paired": {}}
    for s in STRATS:
        pk = [r["prev_kept"][s] for r in rows]
        sp = [r["support"][s] for r in rows if r["support"][s] is not None]
        out["strategies"][s] = {
            "prev_kept_mean": round(sum(pk) / len(pk), 4) if pk else None,
            "prev_missed": sum(1 for x in pk if x == 0),
            "prev_full": sum(1 for x in pk if x >= 0.999),
            "support_mean": round(sum(sp) / len(sp), 4) if sp else None,
            "support_n": len(sp),
            "support_zero": sum(1 for x in sp if x == 0),
            "avg_tokens": round(sum(r["tokens"][s] for r in rows) / len(rows)) if rows else 0,
        }
    for a, b in [("salience_pin", "bm25"), ("salience_pin", "bm25_pin"), ("salience_pin", "salience"), ("salience_pin", "recent")]:
        for metric in ("prev_kept", "support"):
            d = [r[metric][a] - r[metric][b] for r in rows if r[metric][a] is not None and r[metric][b] is not None]
            if d:
                m, lo, hi = _boot(d)
                out["paired"][f"{a} - {b} · {metric}"] = {"diff": round(m, 4), "ci": [round(lo, 4), round(hi, 4)], "n": len(d)}
    return out


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="salience-followups", description=__doc__.split("\n\n")[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--split", default="test")
    ap.add_argument("--budget", type=int, default=8000)
    ap.add_argument("--per-file", type=int, default=30, help="max follow-ups per transcript (spread evenly)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    rows = []
    for f in a.files:
        convs = C.load_path(f)
        cands = [(c, i, p) for c in convs for i, p in candidates(c)]
        if len(cands) > a.per_file:
            step = len(cands) / a.per_file
            cands = [cands[int(k * step)] for k in range(a.per_file)]
        t0 = time.time()
        for k, (c, i, p) in enumerate(cands):
            r = evaluate(c, i, p, a.budget)
            r["file"] = os.path.basename(os.path.dirname(f))
            rows.append(r)
            print(f"\r  {os.path.basename(os.path.dirname(f))[:40]}: {k + 1}/{len(cands)}", end="", flush=True)
        print(f"  ({time.time() - t0:.0f}s)", flush=True)
    s = summarize(rows)
    s.update({"split": a.split, "budget": a.budget, "files": [os.path.basename(os.path.dirname(f)) for f in a.files]})
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump({"summary": s, "rows": rows}, fh, ensure_ascii=False, indent=1)
    print(f"{s['n']} short follow-ups · budget {a.budget} · split {a.split}")
    print(f"{'strategy':<14}{'prev reply kept':>16}{'prev missed':>13}{'support':>10}{'support=0':>11}{'tokens':>9}")
    for k, v in s["strategies"].items():
        sm = "—" if v["support_mean"] is None else f"{100 * v['support_mean']:.0f}%"
        print(f"{k:<14}{100 * v['prev_kept_mean']:>15.0f}%{v['prev_missed']:>13}{sm:>10}{v['support_zero']:>11}{v['avg_tokens']:>9}")
    for k, v in s["paired"].items():
        print(f"  {k}: {100 * v['diff']:+.1f} pts [{100 * v['ci'][0]:+.1f}, {100 * v['ci'][1]:+.1f}] n={v['n']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
