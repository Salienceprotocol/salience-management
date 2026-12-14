"""SalienceBench command line.

  python -m salience.bench layer1 --data data/longmemeval/longmemeval_s_cleaned.json --split dev
  python -m salience.bench qa     --data ... --n 30 --budget 4000 --model qwen2.5-1.5b-instruct
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time

from .. import params as P
from . import longmemeval as LME
from . import metrics as M
from . import strategies as S

DEFAULT_LAYER1 = "recent,bm25,salience_t1,salience_t1_fill,full,oracle"
DEFAULT_BUDGETS = "1000,2000,4000,8000"


def _questions(args):
    qs = LME.load(args.data)
    if args.split != "all":
        qs = [q for q in qs if LME.split_of(q.id) == args.split]
    if args.types:
        keep = set(args.types.split(","))
        qs = [q for q in qs if q.type in keep]
    if args.limit:
        rng = random.Random(args.seed)
        qs = sorted(rng.sample(qs, min(args.limit, len(qs))), key=lambda q: q.id)
    return qs


def _embedder(args, names):
    if not (set(names) & S.NEEDS_EMBEDDER):
        return None
    from .embed import OllamaEmbedder
    return OllamaEmbedder(model=args.embed_model, host=args.host, cache_path=args.cache)


def cmd_layer1(args) -> int:
    names = args.strategies.split(",")
    unknown = [n for n in names if n not in S.STRATEGIES]
    if unknown:
        print("unknown strategies:", unknown, "choose from", list(S.STRATEGIES))
        return 2
    budgets = [int(b) for b in args.budgets.split(",")]
    qs = [q for q in _questions(args) if not q.abstention]
    ctx = S.Context(_embedder(args, names))
    os.makedirs(args.out, exist_ok=True)
    rows_path = os.path.join(args.out, "layer1_rows.jsonl")
    rows, t0 = [], time.time()
    with open(rows_path, "w", encoding="utf-8") as fh:
        for i, q in enumerate(qs, 1):
            for n in names:
                for b in ([None] if n in S.BUDGET_FREE else budgets):
                    kept = S.STRATEGIES[n](q, b, ctx)
                    r = M.record(q, n, b if b is not None else n, kept)
                    rows.append(r)
                    fh.write(json.dumps(r) + "\n")
            if i % 10 == 0 or i == len(qs):
                print(f"  {i}/{len(qs)} questions  ({time.time() - t0:.0f}s)", flush=True)
    summary = M.summarize(rows, iters=args.iters)
    meta = {"dataset": os.path.basename(args.data), "dataset sha256[:16]": LME.dataset_fingerprint(args.data),
            "split": args.split, "questions": len(qs), "budgets (tokens)": budgets, "strategies": names,
            "formula": P.FORMULA_VERSION, "params hash": P.params_hash(),
            "embedder": args.embed_model if ctx.embedder else "none", "seconds": round(time.time() - t0)}
    with open(os.path.join(args.out, "layer1_summary.json"), "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, **summary}, fh, indent=2)
    md = M.render_markdown(summary, meta)
    with open(os.path.join(args.out, "layer1_report.md"), "w", encoding="utf-8") as fh:
        fh.write(md)
    print(md)
    return 0


def cmd_qa(args) -> int:
    from . import qa as Q
    names = args.strategies.split(",")
    qs = _questions(args)
    ctx = S.Context(_embedder(args, names))
    llm = Q.OllamaChat(model=args.model, host=args.host, num_ctx=args.num_ctx)
    grader = None
    if args.judge_ollama:
        grader = Q.OllamaChat(model=args.judge_ollama, host=args.host, num_ctx=4096)
    elif args.judge:
        from ..replay.judge import AnthropicBackend
        grader = AnthropicBackend(model=args.judge)
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "qa_rows.jsonl")
    done = set()
    if os.path.exists(path):                      # resume: skip (question, strategy) pairs already answered
        with open(path, encoding="utf-8") as fh:
            done = {(r["qid"], r["strategy"]) for r in map(json.loads, fh)}
    t0 = time.time()
    with open(path, "a", encoding="utf-8") as fh:
        for i, q in enumerate(qs, 1):
            for n in names:
                if (q.id, n) in done:
                    continue
                kept = S.STRATEGIES[n](q, args.budget, ctx)
                rep = llm.complete(Q.ANSWER_SYSTEM, [{"role": "user", "content": Q.build_prompt(q, kept)}], max_tokens=120)
                row = {"qid": q.id, "type": q.type, "abstention": q.abstention, "strategy": n, "budget": args.budget,
                       "context_tokens": sum(it.tokens for it in kept), "prompt_tokens": rep.input_tokens,
                       "seconds": round(rep.seconds, 1), "reply": rep.text, "answer": q.answer,
                       "contains": None if q.abstention else Q.contains_answer(rep.text, q.answer)}
                if grader is not None:
                    try:
                        row["judge"] = Q.judge(grader, q, rep.text)
                    except Exception as e:  # noqa: BLE001 - recorded, not fatal
                        row["judge"], row["judge_error"] = None, str(e)[:200]
                fh.write(json.dumps(row) + "\n")
                fh.flush()
            print(f"  {i}/{len(qs)} questions  ({time.time() - t0:.0f}s)", flush=True)
    with open(path, encoding="utf-8") as fh:
        rows = [json.loads(l) for l in fh]
    print(render_qa(rows, args))
    return 0


def render_qa(rows: list, args) -> str:
    from ..replay.judge import bootstrap_ci
    by: dict = {}
    for r in rows:
        by.setdefault(r["strategy"], {})[r["qid"]] = r
    L = [f"# Layer 2 QA pilot ({args.model}, budget {args.budget} tokens)", "",
         "| strategy | n | contains-answer | judge | avg context tokens | avg seconds |", "|---|---|---|---|---|---|"]
    mean = lambda xs: (sum(xs) / len(xs)) if xs else None
    pct = lambda x: "-" if x is None else f"{x * 100:.1f}%"
    for s, rs in by.items():
        v = list(rs.values())
        L.append(f"| {s} | {len(v)} | {pct(mean([r['contains'] for r in v if r['contains'] is not None]))} "
                 f"| {pct(mean([r['judge'] for r in v if r.get('judge') is not None]))} "
                 f"| {mean([r['context_tokens'] for r in v]):.0f} | {mean([r['seconds'] for r in v]):.1f} |")
    focus = [s for s in by if s.startswith("salience")]
    L += ["", "Paired difference in contains-answer (95% bootstrap CI):", ""]
    for f in focus:
        for o in by:
            if o == f or o.startswith("salience"):
                continue
            ks = [k for k in by[f].keys() & by[o].keys() if by[f][k]["contains"] is not None]
            if ks:
                m, lo, hi = bootstrap_ci([by[f][k]["contains"] - by[o][k]["contains"] for k in ks])
                L.append(f"- {f} vs {o}: {m * 100:+.1f} pts [{lo * 100:+.1f}, {hi * 100:+.1f}] (n={len(ks)})")
    L += ["", "Contains-answer is a proxy (paraphrases count as wrong); a pilot this small is directional only."]
    return "\n".join(L)


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
    ap = argparse.ArgumentParser(prog="salience-bench")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--data", default="data/longmemeval/longmemeval_s_cleaned.json")
        p.add_argument("--split", default="dev", choices=["dev", "test", "all"],
                       help="dev for development; test is held out for the pre-registered run")
        p.add_argument("--types", default="", help="comma list of question types to keep")
        p.add_argument("--limit", type=int, default=0, help="random sample of N questions (seeded)")
        p.add_argument("--seed", type=int, default=7)
        p.add_argument("--host", default="http://127.0.0.1:11434")
        p.add_argument("--embed-model", default="nomic-embed-text")
        p.add_argument("--cache", default="data/cache/embeddings.sqlite")
        p.add_argument("--out", default="results/longmemeval")

    p1 = sub.add_parser("layer1", help="retrieval metrics at token budgets")
    common(p1)
    p1.add_argument("--strategies", default=DEFAULT_LAYER1)
    p1.add_argument("--budgets", default=DEFAULT_BUDGETS)
    p1.add_argument("--iters", type=int, default=2000)
    p1.set_defaults(fn=cmd_layer1)

    p2 = sub.add_parser("qa", help="answer questions with a local model from each strategy's context")
    common(p2)
    p2.add_argument("--strategies", default="recent,bm25,salience_t1_fill,oracle")
    p2.add_argument("--budget", type=int, default=4000)
    p2.add_argument("--model", default="qwen2.5-1.5b-instruct")
    p2.add_argument("--num-ctx", type=int, default=12288)
    p2.add_argument("--judge", default="", help="optional Claude model id for an LLM judge, e.g. claude-opus-5-5")
    p2.add_argument("--judge-ollama", default="", help="local judge model via Ollama, e.g. qwen3:4b")
    p2.set_defaults(fn=cmd_qa)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
