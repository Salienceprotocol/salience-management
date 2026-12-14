"""salience-replay command line.

  python -m salience.replay sample  examples/sample_logs.jsonl
  python -m salience.replay run     examples/sample_logs.jsonl --budget 2000
  python -m salience.replay run     my_logs.jsonl --budget 2000 --quality 50
"""
from __future__ import annotations

import argparse
import os
import sys
import webbrowser

from .loaders import load_jsonl
from .report import render, to_json
from .run import run_projection


def cmd_run(a) -> int:
    if a.quality > 0:
        from .judge import family
        if not a.judge_model:
            print("--quality needs --judge-model: a judge from a different model family than --answer-model "
                  f"({a.answer_model}). A model grading its own family's answers is biased.", file=sys.stderr)
            return 2
        if family(a.judge_model) == family(a.answer_model) and not a.allow_same_family_judge:
            print(f"--judge-model {a.judge_model} is the same family as --answer-model {a.answer_model}. Use a judge from "
                  "another family (only an Anthropic backend ships; add another provider by implementing complete() in "
                  "salience/replay/judge.py), or pass --allow-same-family-judge for an internal, non-publishable check.",
                  file=sys.stderr)
            return 2
    if a.budget < 0:
        print("--budget must not be negative", file=sys.stderr)
        return 2
    reqs, problems = load_jsonl(a.logs, limit=a.max_requests, chunk_tokens=a.chunk_tokens)
    for p in problems[:10]:
        print("  skipped", p, file=sys.stderr)
    if not reqs:
        print("No usable requests found. Each line needs a JSON object with a 'messages' list.", file=sys.stderr)
        return 2
    print(f"Replaying {len(reqs):,} requests in shadow mode (history budget {a.budget:,} tokens)…")
    results, summary = run_projection(reqs, a.budget, a.price)
    at = summary["avg_tokens"]
    print(f"  prompt tokens per request: full {at['full']:,} · recent {at['recent']:,} · salience {at['salience']:,} "
          f"({summary['token_reduction_vs_full'] * 100:.0f}% fewer than full)")
    er = summary["evidence_recall"]
    if summary["evidence_labelled_requests"]:
        f = lambda v: "—" if v is None else f"{v * 100:.0f}%"
        print(f"  needed facts kept: full {f(er['full'])} · recent {f(er['recent'])} · salience {f(er['salience'])}")
    print(f"  duplicates {summary['duplicates_found']} · risky items blocked {summary['risk_blocked_items']}")

    quality = None
    if a.quality > 0:
        from .judge import AnthropicBackend, run_quality
        n = min(a.quality, len(reqs))
        print(f"\nQuality check on {n} sampled requests: {n * 3} answer calls ({a.answer_model}) + {n} judge calls ({a.judge_model}).")
        print("  Sampled request text is sent to the model provider. Credentials: `ant auth login` or ANTHROPIC_API_KEY.")
        try:
            answerer = AnthropicBackend(a.answer_model)
            judge = AnthropicBackend(a.judge_model)
        except ImportError:
            print("  The quality check needs the Anthropic SDK: pip install anthropic   (projection results above are still valid)", file=sys.stderr)
            return 3
        quality = run_quality(reqs, results, answerer, judge, n, seed=a.seed)
        ms = quality["mean_score"]
        if quality["samples"]:
            print(f"  mean score: full {ms['full']} · recent {ms['recent']} · salience {ms['salience']}  "
                  f"(salience − full {quality['diff_vs_full']['mean']:+.2f}, 95% CI {quality['diff_vs_full']['ci95']})")
        if quality["same_family_warning"]:
            print("  note: judge and answer model are the same family; use a different-family judge for published results.")

    texts = {(r.id, it.id): it.text for r in reqs for it in r.items}
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write(render(summary, results, quality, os.path.basename(a.logs), texts))
    print(f"\nReport: {os.path.abspath(a.out)}")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            fh.write(to_json(summary, results, quality))
        print(f"JSON:   {os.path.abspath(a.json)}")
    if a.open:
        webbrowser.open("file://" + os.path.abspath(a.out))
    return 0


def cmd_sample(a) -> int:
    from ..examples_data import write_sample_logs
    n = write_sample_logs(a.path, n=a.n, seed=a.seed)
    print(f"Wrote {n} sample requests to {os.path.abspath(a.path)}")
    return 0


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):            # Windows consoles default to a legacy code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="salience-replay", description="Replay your LLM logs through Salience in shadow mode.")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="replay a JSONL log file and write a report")
    r.add_argument("logs")
    r.add_argument("--budget", type=int, default=2000, help="token budget for conversation history (default 2000)")
    r.add_argument("--price", type=float, default=4.0, help="input price in $ per million tokens, for cost projection (default 4.0)")
    r.add_argument("--out", default="salience-report.html")
    r.add_argument("--json", default=None, help="also write machine-readable results here")
    r.add_argument("--max-requests", type=int, default=None)
    r.add_argument("--chunk-tokens", type=int, default=350, help="split longer messages into chunks of about this size")
    r.add_argument("--quality", type=int, default=0, help="run the quality check on N sampled requests (uses API calls)")
    r.add_argument("--answer-model", default="claude-opus-5-5")
    r.add_argument("--judge-model", default=None,
                   help="required with --quality: a model from a different family than --answer-model")
    r.add_argument("--allow-same-family-judge", action="store_true",
                   help="allow a same-family judge (internal checks only; the report marks the result as not publishable)")
    r.add_argument("--seed", type=int, default=7)
    r.add_argument("--open", action="store_true", help="open the report in the browser")
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("sample", help="write synthetic sample logs (with labelled evidence) to try the tool")
    s.add_argument("path", nargs="?", default="examples/sample_logs.jsonl")
    s.add_argument("--n", type=int, default=40)
    s.add_argument("--seed", type=int, default=42)
    s.set_defaults(fn=cmd_sample)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
