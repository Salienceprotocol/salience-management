"""Grid search for formula 0.2.0 settings on DEV data only.

Each question is scored once; every configuration then recombines the stored factors
(relevance mix, adjacency, relevance weight) and re-runs selection (density exponent,
redundancy penalty). Objective: salience minus BM25 at equal budgets, averaged over
LongMemEval dev questions (turn recall) and dev chat sessions (reply-detail recall).

  python -m salience.bench.tune --lme 150 --sessions <transcript.jsonl> --out results/tune
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import random
import time
from multiprocessing import Pool

from .. import params as P
from ..score import adjacent_relevance, combine, score_items
from ..select import select

GRID = {
    "bm25_mix": [0.4, 0.7, 1.0],
    "adjacency": [0.0, 0.4, 0.7],
    "w_rel": [0.35, 0.55, 0.75],
    "beta": [0.0, 0.5],
    "lam": [0.3, 0.6],
}
CONFIGS = [dict(zip(GRID, v)) for v in itertools.product(*GRID.values())]


def weights(w_rel: float) -> dict:
    base = {k: v for k, v in P.VALUE_WEIGHTS.items() if k != "relevance"}
    tot = sum(base.values())
    return {"relevance": w_rel, **{k: v / tot * (1 - w_rel) for k, v in base.items()}}


def _fill_rank(items, scores, budget):
    out, used = set(), 0
    for _, it in sorted(zip(scores, items), key=lambda p: -p[0]):
        if used + it.tokens <= budget:
            out.add(it.id)
            used += it.tokens
    return out


def _prep(job):
    """Score once. job = (kind, payload). Returns what evaluation needs."""
    kind, q = job
    if kind == "lme":
        items, task, ev = q.items, q.question, q.evidence_ids
        scored = score_items(items, task, now_ts=q.ts)
    else:
        req = q
        items, task, ev = req.items, req.task, req.evidence
        scored = score_items(items, task, now_turn=len(req.original_messages) - 1)
    order = sorted(range(len(items)), key=lambda i: (items[i].turn if items[i].turn is not None else 10 ** 9,
                                                     items[i].ts if items[i].ts is not None else 0.0, i))
    bm = [s.factors["_bm25"] for s in scored]
    return kind, items, scored, order, ev, task, bm


def _metric(kind, kept_ids, items, ev):
    if kind == "lme":
        turns = {i.split("#")[0] for i in ev}
        got = {i.split("#")[0] for i in kept_ids} & turns
        return len(got) / len(turns)
    from ..chats import term_recall
    by = {it.id: it.text for it in items}
    return term_recall(ev, [by[i] for i in kept_ids])


def _evaluate(args):
    job, budgets = args
    kind, items, scored, order, ev, task, bm = _prep(job)
    base = {b: _metric(kind, _fill_rank(items, bm, b), items, ev) for b in budgets}
    res = []
    for ci, c in enumerate(CONFIGS):
        raw = [c["bm25_mix"] * s.factors["_bm25"] + (1 - c["bm25_mix"]) * s.factors["_lex"] for s in scored]
        rel = adjacent_relevance(items, order, raw, c["adjacency"])
        w = weights(c["w_rel"])
        for s, r in zip(scored, rel):
            f = dict(s.factors, relevance=min(1.0, r))
            s.salience = combine(f, s.decay, w, 1.0)[1]
        for b in budgets:
            sel = select(scored, b, redundancy_lambda=c["lam"], density_exponent=c["beta"], min_salience=0.0)
            res.append((ci, b, _metric(kind, sel.kept_ids(), items, ev) - base[b], base[b]))
    return kind, res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--lme", type=int, default=150, help="LongMemEval dev questions to sample")
    ap.add_argument("--data", default="data/longmemeval/longmemeval_s_cleaned.json")
    ap.add_argument("--sessions", nargs="*", default=[], help="dev chat transcripts")
    ap.add_argument("--budgets", default="2000,8000")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", default="results/tune")
    a = ap.parse_args(argv)
    budgets = [int(x) for x in a.budgets.split(",")]
    jobs = []
    if a.lme:
        from . import longmemeval as L
        qs = [q for q in L.load(a.data) if L.split_of(q.id) == "dev" and not q.abstention]
        jobs += [("lme", q) for q in random.Random(7).sample(qs, min(a.lme, len(qs)))]
    from .. import chats as C
    for path in a.sessions:
        convs = C.load_path(path)
        for c in convs:
            for i in C._candidates(c, 4, 0):
                req, _ = C._build(c, i, 350)
                if req.evidence:
                    jobs.append(("chat", req))
    print(f"{len(jobs)} dev questions ({sum(j[0] == 'lme' for j in jobs)} LongMemEval, "
          f"{sum(j[0] == 'chat' for j in jobs)} chat) x {len(CONFIGS)} configs x {len(budgets)} budgets", flush=True)
    t0 = time.time()
    acc = {}
    with Pool(a.workers) as pool:
        for k, (kind, res) in enumerate(pool.imap_unordered(_evaluate, [(j, budgets) for j in jobs]), 1):
            for ci, b, d, base in res:
                acc.setdefault((kind, ci, b), []).append(d)
            if k % 10 == 0 or k == len(jobs):
                print(f"  {k}/{len(jobs)} ({time.time() - t0:.0f}s)", flush=True)
    kinds = sorted({k for k, _, _ in acc})
    table = []
    for ci, c in enumerate(CONFIGS):
        row = dict(c)
        for kind in kinds:
            for b in budgets:
                v = acc.get((kind, ci, b))
                row[f"{kind}_{b}"] = sum(v) / len(v) if v else None
        vals = [row[f"{k}_{b}"] for k in kinds for b in budgets if row[f"{k}_{b}"] is not None]
        row["objective"] = sum(vals) / len(vals)
        table.append(row)
    table.sort(key=lambda r: -r["objective"])
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "grid.json"), "w") as fh:
        json.dump({"budgets": budgets, "questions": len(jobs), "grid": GRID, "results": table}, fh, indent=1)
    cols = [f"{k}_{b}" for k in kinds for b in budgets]
    print("top configs (salience minus BM25, recall points):")
    for r in table[:10]:
        print("  " + " ".join(f"{k}={r[k]}" for k in GRID) + " | " + " ".join(f"{c}={r[c] * 100:+.1f}" for c in cols) + f" | obj {r['objective'] * 100:+.2f}")


if __name__ == "__main__":
    main()
