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


# ---------- other AIs over their HTTP APIs (standard library only). Keys: environment variables GEMINI_API_KEY,
# OPENAI_API_KEY and DEEPSEEK_API_KEY, or lines KEY=value in ~/.salience-test-keys.env (outside the repo; never commit keys).
class OutOfCredit(RuntimeError):
    """The pay-per-use account has no balance left (DeepSeek answers HTTP 402)."""


def _key(name):
    if os.environ.get(name):
        return os.environ[name].strip()
    p = os.path.join(os.path.expanduser("~"), ".salience-test-keys.env")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            k, _, v = line.partition("=")
            if k.strip() == name and v.strip():
                return v.strip().strip('"')
    raise SystemExit(f"{name} is not set: put {name}=... in ~/.salience-test-keys.env or the environment")


def _post(url, body, headers, timeout=600):
    import urllib.request, urllib.error
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except Exception:
            return e.code, {"error": {"message": str(e)}}
    except Exception as e:                      # network errors: retried by the caller
        return 0, {"error": {"message": f"{type(e).__name__}: {e}"}}


# DeepSeek thinking costs output tokens: off for answers (like the earlier runs), low for the grader.
DS_THINK = {"deepseek-flash": {"thinking": {"type": "disabled"}}, "deepseek-v4-pro": {"reasoning_effort": "low"}}


def _api(prompt, model, system, json_mode=False):
    """One call to Gemini or OpenAI. Returns (text, input_tokens, output_tokens)."""
    for attempt in range(40):
        if model.startswith("gemini"):
            body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0, "thinkingConfig": {"thinkingBudget": 0},
                                         **({"responseMimeType": "application/json"} if json_mode else {})}}
            code, d = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", body,
                            {"x-goog-api-key": _key("GEMINI_API_KEY")})
            if code == 200 and d.get("candidates"):
                parts = (d["candidates"][0].get("content") or {}).get("parts") or [{"text": ""}]
                u = d.get("usageMetadata", {})
                return "".join(x.get("text", "") for x in parts), u.get("promptTokenCount", 0), \
                    u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0)
        else:                                    # OpenAI, and DeepSeek (same request format)
            ds = model.startswith("deepseek")
            body = {"model": model, "temperature": 0, "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                    **({"response_format": {"type": "json_object"}} if json_mode else {}),
                    **(DS_THINK.get(model, {}) if ds else {})}
            code, d = _post("https://api.deepseek.com/chat/completions" if ds else "https://api.openai.com/v1/chat/completions", body,
                            {"Authorization": "Bearer " + _key("DEEPSEEK_API_KEY" if ds else "OPENAI_API_KEY")})
            if code == 200 and d.get("choices"):
                u = d.get("usage", {})
                return d["choices"][0]["message"]["content"] or "", u.get("prompt_tokens", 0), u.get("completion_tokens", 0)
        err = str((d.get("error") or {}).get("message") or d)[:200]
        if code == 402 or "insufficient balance" in err.lower():
            raise OutOfCredit(f"{model}: {err}")
        if code in (400, 401, 403, 404) and "quota" not in err.lower():
            raise RuntimeError(f"{model}: {code} {err}")      # a bad request or key: retrying won't help
        print(f"  retry {attempt + 1}: {code} {err}", flush=True)
        time.sleep(min(300, 15 * (attempt + 1)))
    raise RuntimeError(f"{model}: gave up after retries")


# ---------- your own sign-ins, like Salience Coder: ChatGPT through the Codex CLI, Gemini through the Gemini CLI.
# model "codex" or "codex:<model>" uses your ChatGPT plan; "gemini-cli" or "gemini-cli:<model>" your Google account.
CODEX = os.environ.get("CODEX_BIN") or next((os.path.join(r, f) for r in [os.path.join(os.path.expanduser("~"), ".vscode", "extensions")]
         if os.path.isdir(r) for d in sorted(os.listdir(r), reverse=True) if d.startswith("openai.chatgpt-")
         for f in [os.path.join(d, "bin", "windows-x86_64", "codex.exe")] if os.path.exists(os.path.join(r, f))), "codex")
GEMINI_CLI = os.environ.get("GEMINI_CLI_BIN", "gemini.cmd" if os.name == "nt" else "gemini")
EMPTY = os.path.join(os.path.expanduser("~"), ".salience-test-empty")      # tools run here and see nothing


def _cli(prompt, model, system):
    """One call through a signed-in CLI. Returns (text, input_tokens, output_tokens)."""
    os.makedirs(EMPTY, exist_ok=True)
    name, _, sub = model.partition(":")
    for attempt in range(40):
        if name == "codex":
            args = [CODEX, "exec", "--ephemeral", "--skip-git-repo-check", "--ignore-user-config", "--ignore-rules", "-s", "read-only",
                    "--json", "--color", "never", "-c", 'web_search="disabled"', "-c", 'approval_policy="never"',
                    "-c", 'shell_environment_policy.inherit="none"', "-c", 'model_reasoning_effort="low"'] + (["-m", sub] if sub else []) + ["-"]
            inp = f"# INSTRUCTIONS (follow these; do not run commands, read files or use any tool, just answer)\n{system}\n\n# REQUEST\n{prompt}"
            p = subprocess.run(args, input=inp, capture_output=True, text=True, encoding="utf-8", cwd=EMPTY, timeout=900)
            text, usage, err = None, {}, None
            for line in p.stdout.splitlines():
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if ev.get("type") == "item.completed" and (ev.get("item") or {}).get("type") == "agent_message":
                    text = ev["item"].get("text")
                elif ev.get("type") == "turn.completed":
                    usage = ev.get("usage") or {}
                elif ev.get("type") in ("error", "turn.failed"):
                    err = (ev.get("error") or {}).get("message") or ev.get("message")
            if text is not None:
                return text, usage.get("input_tokens", 0), usage.get("output_tokens", 0)
            err = err or (p.stderr or p.stdout)[-300:]
        else:
            sysfile = os.path.join(EMPTY, "..", ".salience-test-system.md")
            open(sysfile, "w", encoding="utf-8").write(system + "\nDo not use any tool, do not read files: answer from the message only.")
            args = [GEMINI_CLI, "-p", "Answer the message on standard input.", "--output-format", "json"] + (["-m", sub] if sub else [])
            p = subprocess.run(args, input=prompt, capture_output=True, text=True, encoding="utf-8", cwd=EMPTY, timeout=900,
                               env={**os.environ, "GEMINI_SYSTEM_MD": os.path.abspath(sysfile)}, shell=False)
            try:
                d = json.loads(p.stdout[p.stdout.index("{"):])
                if d.get("response") is not None:
                    tin = tout = 0
                    for m in ((d.get("stats") or {}).get("models") or {}).values():
                        t = m.get("tokens") or {}
                        tin += t.get("prompt", 0); tout += t.get("candidates", 0) + t.get("thoughts", 0)
                    return d["response"], tin, tout
                err = str(d.get("error") or d)[:300]
            except ValueError:
                err = (p.stderr or p.stdout)[-300:]
        if any(x in str(err).lower() for x in ("not logged in", "login", "auth", "not supported", "context window", "too long", "maximum context")) and "rate" not in str(err).lower():
            raise RuntimeError(f"{name}: sign in first ({str(err)[:200]})")
        print(f"  retry {attempt + 1}: {str(err)[:200]}", flush=True)
        time.sleep(900 if any(x in str(err).lower() for x in ("limit", "quota", "429", "exhausted")) else 30)
    raise RuntimeError(f"{name}: gave up after retries")


def _dry(model, judge=False):
    """Offline stand-ins for testing the drivers: "dry" answers, "dry-broke" acts like an account out of credit."""
    if model == "dry-broke":
        raise OutOfCredit("dry-broke: Insufficient Balance (simulated)")
    if judge:
        return {"present": [1], "missing": [], "outdated_as_current": [], "other_errors": [], "correct": True}, 0.0
    return {"reply": "dry answer", "seconds": 0.0, "cost_usd": 0, "input_tokens": 0, "output_tokens": 0, "cache_read": 0, "cache_write": 0}


def call(prompt, model, system=SYSTEM):
    """One answer. Returns the reply, seconds, cost (as Claude Code reports it) and token counts.
    model: a Claude Code model name (sonnet, opus), or gemini-* / gpt-* to use that AI's API instead."""
    if model.startswith("dry"):
        return _dry(model)
    if model.startswith(("gemini", "gpt", "codex", "deepseek")):
        t0 = time.time()
        text, tin, tout = (_cli if model.startswith(("codex", "gemini-cli")) else _api)(prompt, model, system)
        return {"reply": text, "seconds": round(time.time() - t0, 1), "cost_usd": None, "input_tokens": tin,
                "output_tokens": tout, "cache_read": 0, "cache_write": 0}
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
    if model.startswith("dry"):
        return _dry(model, judge=True)
    if model.startswith(("gemini", "gpt", "codex", "deepseek")):
        for attempt in range(5):
            text, tin, tout = (_cli(prompt, model, JUDGE_SYSTEM) if model.startswith(("codex", "gemini-cli"))
                               else _api(prompt, model, JUDGE_SYSTEM, json_mode=True))
            try:
                obj, _ = json.JSONDecoder().raw_decode(text[text.index("{"):])
                from score import list_price
                return obj, list_price({"model": model, "input_tokens": tin, "output_tokens": tout})
            except ValueError:
                print("  judge reply was not JSON, asking again", flush=True)
        raise RuntimeError("judge did not return JSON")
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
