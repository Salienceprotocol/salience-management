"""Quality check (optional, costs API calls): does answer quality hold with less context?

For each sampled request, the model under test answers three times with:
  full     the whole logged history
  recent   newest messages at the same token budget as Salience (the usual baseline)
  salience what Salience selected
A judge then sees the FULL conversation (as the source of truth) and rates the three answers
1-5 in a shuffled, unlabelled order. We report mean scores, win/tie/loss vs each baseline and
bootstrap 95% confidence intervals, plus real input tokens and latency per arm.

The pre-registration asks for a judge from a different model family than the model under test.
Only an Anthropic backend ships here; if both models are Claude, the report says so.
Add other providers by implementing the same `complete()` method."""
from __future__ import annotations

import json
import random
import re
import time
from dataclasses import dataclass
from typing import Optional

ARMS = ("full", "recent", "salience")
FALLBACK_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-opus-5", "claude-fable-5-2", "claude-fable-5-1")


class Refused(Exception):
    pass


@dataclass
class Completion:
    text: str
    input_tokens: int
    output_tokens: int
    seconds: float
    model: str


class AnthropicBackend:
    """Claude via the official SDK (`pip install anthropic`). Credentials come from the
    environment: `ant auth login`, or ANTHROPIC_API_KEY."""

    def __init__(self, model: str = "claude-opus-5-5", effort: str = "medium"):
        import anthropic  # imported here so projection mode needs no third-party package
        self.anthropic = anthropic
        self.client = anthropic.Anthropic()
        self.model = model
        self.effort = effort

    def complete(self, system: str, messages: list, max_tokens: int = 4000) -> Completion:
        kwargs = dict(model=self.model, max_tokens=max_tokens, messages=messages,
                      output_config={"effort": self.effort})
        if system:
            kwargs["system"] = system
        t0 = time.perf_counter()
        if self.model in FALLBACK_MODELS:
            # Server-side refusal fallback: a declined request is re-run on a fallback model
            # chosen by the API, inside the same call.
            resp = self.client.beta.messages.create(betas=["server-side-fallback-2026-07-01"],
                                                    fallbacks="default", **kwargs)
        else:
            resp = self.client.messages.create(**kwargs)
        secs = time.perf_counter() - t0
        if resp.stop_reason == "refusal":
            raise Refused(getattr(resp.stop_details, "category", None) or "refusal")
        text = "".join(b.text for b in resp.content if b.type == "text")
        return Completion(text=text, input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens,
                          seconds=secs, model=resp.model)


def family(model: str) -> str:
    m = model.lower()
    for name in ("claude", "gpt", "o1", "o3", "o4", "gemini", "llama", "mistral", "qwen", "deepseek"):
        if name in m:
            return "openai" if name in ("gpt", "o1", "o3", "o4") else name
    return m.split("-")[0]


def to_messages(selection, task: str) -> list:
    """Kept items → a valid alternating message list. Tool outputs become user turns."""
    msgs = []
    for s in selection.kept:
        role = "assistant" if s.item.role == "assistant" else "user"
        text = s.item.text if s.item.role in ("user", "assistant") else f"[{s.item.role} output]\n{s.item.text}"
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"] += "\n\n" + text
        else:
            msgs.append({"role": role, "content": text})
    if msgs and msgs[0]["role"] == "assistant":
        msgs.insert(0, {"role": "user", "content": "(earlier conversation)"})
    if msgs and msgs[-1]["role"] == "user":
        msgs[-1]["content"] += "\n\n" + task
    else:
        msgs.append({"role": "user", "content": task})
    return msgs


JUDGE_SYSTEM = (
    "You grade answers from an AI assistant. You are given the complete conversation, which is the "
    "source of truth, the user's final question, and several candidate answers. Rate each answer from "
    "1 to 5 for correctness and helpfulness given everything in the conversation, including the user's "
    "stated preferences and any corrections they made. 5 = fully correct and follows the user's "
    "preferences; 3 = partly correct or misses something the conversation established; 1 = wrong or "
    "unhelpful. Judge content, not length. Reply with only a JSON object mapping each answer label to "
    "its integer score, plus a key \"reason\" with one short sentence, for example "
    "{\"A\": 4, \"B\": 2, \"C\": 5, \"reason\": \"...\"}."
)


def judge_prompt(req, answers: dict, order: list) -> str:
    convo = "\n\n".join(f"[{role}]\n{text}" for role, text in req.original_messages[:-1])
    lines = [f"<conversation>\n{('[system]' + chr(10) + req.system + chr(10) + chr(10)) if req.system else ''}{convo}\n</conversation>",
             f"<final_question>\n{req.task}\n</final_question>"]
    for label, arm in zip("ABC", order):
        lines.append(f"<answer label=\"{label}\">\n{answers[arm]}\n</answer>")
    return "\n\n".join(lines)


def parse_scores(text: str, labels: str = "ABC") -> Optional[dict]:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    out = {}
    for lab in labels:
        try:
            v = int(obj[lab])
        except (KeyError, TypeError, ValueError):
            return None
        if not 1 <= v <= 5:
            return None
        out[lab] = v
    out["reason"] = str(obj.get("reason", ""))[:300]
    return out


def bootstrap_ci(diffs: list, iters: int = 2000, seed: int = 7) -> tuple[float, float, float]:
    if not diffs:
        return 0.0, 0.0, 0.0
    rng = random.Random(seed)
    n = len(diffs)
    means = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(iters))
    return sum(diffs) / n, means[int(0.025 * iters)], means[int(0.975 * iters) - 1]


def run_quality(requests: list, results: list, answerer, judge, n: int, seed: int = 7, log=print) -> dict:
    rng = random.Random(seed)
    idx = list(range(len(requests)))
    rng.shuffle(idx)
    idx = idx[:n]
    samples, failures = [], []
    for k, i in enumerate(idx, 1):
        req, res = requests[i], results[i]
        try:
            answers, usage = {}, {}
            for arm in ARMS:
                c = answerer.complete(req.system, to_messages(res["_selections"][arm], req.task), max_tokens=2000)
                answers[arm] = c.text
                usage[arm] = {"input_tokens": c.input_tokens, "output_tokens": c.output_tokens, "seconds": round(c.seconds, 3)}
            order = list(ARMS)
            rng.shuffle(order)
            j = judge.complete(JUDGE_SYSTEM, [{"role": "user", "content": judge_prompt(req, answers, order)}], max_tokens=1000)
            sc = parse_scores(j.text)
            if sc is None:
                failures.append({"id": req.id, "error": "judge reply was not valid JSON scores"})
                continue
            scores = {arm: sc[lab] for lab, arm in zip("ABC", order)}
            samples.append({"id": req.id, "scores": scores, "reason": sc["reason"], "usage": usage, "answers": answers})
            log(f"  [{k}/{len(idx)}] {req.id}: full {scores['full']} · recent {scores['recent']} · salience {scores['salience']}")
        except Refused as e:
            failures.append({"id": req.id, "error": f"refused ({e})"})
        except Exception as e:  # noqa: BLE001 - one bad sample must not stop the run; it is reported
            failures.append({"id": req.id, "error": f"{type(e).__name__}: {e}"})
    return summarize_quality(samples, failures, answerer, judge)


def summarize_quality(samples: list, failures: list, answerer, judge) -> dict:
    def wtl(a, b):
        w = sum(1 for s in samples if s["scores"][a] > s["scores"][b])
        l = sum(1 for s in samples if s["scores"][a] < s["scores"][b])
        return {"wins": w, "ties": len(samples) - w - l, "losses": l}

    out = {
        "samples": len(samples), "failures": failures,
        "answer_model": getattr(answerer, "model", "?"), "judge_model": getattr(judge, "model", "?"),
        "mean_score": {a: round(sum(s["scores"][a] for s in samples) / len(samples), 3) if samples else None for a in ARMS},
        "salience_vs_full": wtl("salience", "full"),
        "salience_vs_recent": wtl("salience", "recent"),
        "mean_input_tokens": {a: round(sum(s["usage"][a]["input_tokens"] for s in samples) / len(samples)) if samples else None for a in ARMS},
        "mean_seconds": {a: round(sum(s["usage"][a]["seconds"] for s in samples) / len(samples), 3) if samples else None for a in ARMS},
        "per_sample": samples,
    }
    for base in ("full", "recent"):
        m, lo, hi = bootstrap_ci([s["scores"]["salience"] - s["scores"][base] for s in samples])
        out[f"diff_vs_{base}"] = {"mean": round(m, 3), "ci95": [round(lo, 3), round(hi, 3)]}
    out["same_family_warning"] = family(out["answer_model"]) == family(out["judge_model"])
    return out
