"""Shared parts of the 10K-message test: one stateless model call through the Claude Code CLI, prompts, formatting.

Every call is a fresh `claude -p` run with no tools, no MCP servers, no session and prompt caching off, so each
answer sees only the prompt this test builds. It uses whatever plan or API key your Claude Code is signed in with.
Set CLAUDE_BIN if `claude` is not on your PATH."""
import json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))       # use this repo's salience package (pip install also works)
from salience import Salience                             # noqa: E402,F401
from salience.text import est_tokens, split_chunks        # noqa: E402,F401

CLAUDE = os.environ.get("CLAUDE_BIN", "claude")
SYSTEM = ("You are a senior Solana engineer helping a founder build a product over one very long conversation. "
          "Be brief: at most 120 words of prose, code blocks at most 25 lines. "
          "Follow every decision made earlier in the conversation; when a decision was changed, use the latest one.")
SUMMARY_SYSTEM = "You maintain a running summary of a long project conversation. Reply with the updated summary only."
JUDGE_SYSTEM = "You are a strict Solana security reviewer grading code against a written spec. Reply with JSON only."
ENV = {**os.environ, "DISABLE_PROMPT_CACHING": "1", "MAX_THINKING_TOKENS": "0"}


def _run(prompt, model, system, timeout):
    return subprocess.run([CLAUDE, "-p", "--model", model, "--system-prompt", system, "--tools", "", "--strict-mcp-config",
                           "--setting-sources", "project", "--no-session-persistence", "--output-format", "json"],
                          input=prompt, capture_output=True, text=True, encoding="utf-8", cwd=HERE, timeout=timeout, env=ENV)


def call(prompt, model, system=SYSTEM):
    """One answer. Returns the reply, seconds, cost (as Claude Code reports it) and token counts."""
    t0, err = time.time(), None
    for attempt in range(60):
        p = _run(prompt, model, system, 600)
        try:
            d = json.loads(p.stdout)
            if not d.get("is_error"):
                u = d["usage"]
                return {"reply": d["result"], "seconds": round(time.time() - t0, 1), "cost_usd": d.get("total_cost_usd"),
                        "input_tokens": u["input_tokens"] + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0),
                        "output_tokens": u["output_tokens"], "cache_read": u.get("cache_read_input_tokens", 0),
                        "cache_write": u.get("cache_creation_input_tokens", 0)}
            err = d.get("result")
        except (json.JSONDecodeError, KeyError):
            err = (p.stdout or p.stderr)[-300:]
        if "too long" in str(err).lower():
            raise RuntimeError(f"prompt too long for the window: {str(err)[:200]}")
        print(f"  retry {attempt + 1}: {str(err)[:200]}", flush=True)
        time.sleep(600 if "limit" in str(err).lower() else 30 * min(attempt + 1, 6))   # usage limit: wait 10 min
    raise RuntimeError(err)


def ask_json(prompt, model="opus"):
    """One judge call that must answer with a JSON object. Returns (object, cost)."""
    err = None
    for attempt in range(40):
        p = _run(prompt, model, JUDGE_SYSTEM, 900)
        try:
            d = json.loads(p.stdout)
            if not d.get("is_error"):
                t = d["result"]
                obj, _ = json.JSONDecoder().raw_decode(t[t.index("{"):])
                return obj, d.get("total_cost_usd", 0)
            err = d.get("result")
        except (json.JSONDecodeError, KeyError, ValueError):
            err = (p.stdout or p.stderr)[-300:]
        print("  retry", attempt + 1, str(err)[:150], flush=True)
        time.sleep(600 if "limit" in str(err).lower() else 30)
    raise RuntimeError(f"judge failed: {err}")


def fmt(msgs):
    return "\n\n".join(f"### {r}\n{t}" for r, t in msgs)
