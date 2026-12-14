"""Layer 1 retrieval metrics and summaries with paired bootstrap confidence intervals."""
from __future__ import annotations

from collections import defaultdict

from ..replay.judge import bootstrap_ci


def _turn(iid: str) -> str:
    return iid.split("#", 1)[0]


def record(q, strategy: str, budget, kept: list) -> dict:
    ids = {it.id for it in kept}
    ev_turns = {_turn(i) for i in q.evidence_ids}
    got_turns = {_turn(i) for i in ids} & ev_turns
    kept_sessions = {it.meta["session"] for it in kept}
    ans = set(q.answer_sessions)
    return {
        "qid": q.id, "type": q.type, "strategy": strategy, "budget": budget,
        "tokens": sum(it.tokens for it in kept), "items": len(kept), "haystack_tokens": q.total_tokens,
        "turn_recall": (len(got_turns) / len(ev_turns)) if ev_turns else None,
        "all_evidence": (1.0 if got_turns == ev_turns else 0.0) if ev_turns else None,
        "session_recall": (len(kept_sessions & ans) / len(ans)) if ans else None,
    }


METRICS = ("turn_recall", "session_recall", "all_evidence", "tokens")


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return (sum(xs) / len(xs)) if xs else None


def summarize(rows: list, focus: str = "salience_t1", iters: int = 2000) -> dict:
    by = defaultdict(list)
    for r in rows:
        by[(r["strategy"], r["budget"])].append(r)
    table = []
    for (s, b), rs in sorted(by.items(), key=lambda kv: (str(kv[0][1]), kv[0][0])):
        row = {"strategy": s, "budget": b, "n": len(rs)}
        for m in METRICS:
            row[m] = _mean(r[m] for r in rs)
        types = defaultdict(list)
        for r in rs:
            types[r["type"]].append(r["turn_recall"])
        row["turn_recall_by_type"] = {t: _mean(v) for t, v in sorted(types.items())}
        table.append(row)

    # Paired comparisons: each salience variant vs each baseline at the same budget, same questions.
    comps = []
    budgets = sorted({b for (_, b) in by if isinstance(b, int)})
    sal = sorted({s for (s, _) in by if s.startswith("salience")})
    base = sorted({s for (s, _) in by if not s.startswith("salience") and s not in ("full", "oracle")})
    for b in budgets:
        for s in sal:
            a = {r["qid"]: r for r in by.get((s, b), [])}
            for o in base:
                c = {r["qid"]: r for r in by.get((o, b), [])}
                for m in ("turn_recall", "all_evidence"):
                    diffs = [a[k][m] - c[k][m] for k in a.keys() & c.keys() if a[k][m] is not None and c[k][m] is not None]
                    if not diffs:
                        continue
                    mean, lo, hi = bootstrap_ci(diffs, iters=iters)
                    tok = [a[k]["tokens"] - c[k]["tokens"] for k in a.keys() & c.keys()]
                    comps.append({"budget": b, "salience": s, "baseline": o, "metric": m, "n": len(diffs),
                                  "diff": mean, "ci_low": lo, "ci_high": hi, "token_diff": _mean(tok),
                                  "significant": lo > 0 or hi < 0})
    return {"table": table, "comparisons": comps}


def render_markdown(summary: dict, meta: dict) -> str:
    L = ["# SalienceBench Layer 1: LongMemEval retrieval", ""]
    for k, v in meta.items():
        L.append(f"- **{k}**: {v}")
    L += ["", "Turn recall = share of the answer-bearing turns that made it into the context. "
          "All-evidence = share of questions where every answer-bearing turn made it. "
          "Abstention questions are excluded (they have no evidence).", ""]
    L += ["| budget | strategy | n | turn recall | all evidence | session recall | avg tokens |",
          "|---|---|---|---|---|---|---|"]
    pct = lambda x: "-" if x is None else f"{x * 100:.1f}%"
    for r in summary["table"]:
        L.append(f"| {r['budget']} | {r['strategy']} | {r['n']} | {pct(r['turn_recall'])} | {pct(r['all_evidence'])} "
                 f"| {pct(r['session_recall'])} | {r['tokens']:.0f} |")
    L += ["", "## Paired differences (salience minus baseline, 95% bootstrap CI)", "",
          "| budget | salience | baseline | metric | diff | 95% CI | token diff | n |", "|---|---|---|---|---|---|---|---|"]
    for c in summary["comparisons"]:
        star = " *" if c["significant"] else ""
        L.append(f"| {c['budget']} | {c['salience']} | {c['baseline']} | {c['metric']} | {c['diff'] * 100:+.1f} pts{star} "
                 f"| [{c['ci_low'] * 100:+.1f}, {c['ci_high'] * 100:+.1f}] | {c['token_diff']:+.0f} | {c['n']} |")
    L += ["", "`*` = the 95% interval excludes zero.", ""]
    types = sorted({t for r in summary["table"] for t in r["turn_recall_by_type"]})
    if types:
        L += ["## Turn recall by question type", "", "| budget | strategy | " + " | ".join(types) + " |",
              "|---|---|" + "---|" * len(types)]
        for r in summary["table"]:
            L.append(f"| {r['budget']} | {r['strategy']} | " + " | ".join(pct(r["turn_recall_by_type"].get(t)) for t in types) + " |")
    return "\n".join(L) + "\n"
