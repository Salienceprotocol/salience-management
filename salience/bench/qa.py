"""Layer 2 QA pilot: answer LongMemEval questions from each strategy's selected context with a
small open model (via Ollama), then grade. Grading: a cheap 'contains the answer' proxy, plus an
optional LLM judge (any backend with .complete(system, messages, max_tokens) -> .text)."""
from __future__ import annotations

import json
import re
import time
import urllib.request
from dataclasses import dataclass


@dataclass
class Reply:
    text: str
    input_tokens: int
    output_tokens: int
    seconds: float
    model: str


class OllamaChat:
    def __init__(self, model: str = "qwen2.5-1.5b-instruct", host: str = "http://127.0.0.1:11434",
                 num_ctx: int = 12288, temperature: float = 0.0, seed: int = 7, think=None):
        self.model, self.host, self.think = model, host.rstrip("/"), think
        self.options = {"num_ctx": num_ctx, "temperature": temperature, "seed": seed}

    def complete(self, system: str, messages: list, max_tokens: int = 200) -> Reply:
        msgs = ([{"role": "system", "content": system}] if system else []) + messages
        req_body = {"model": self.model, "messages": msgs, "stream": False,
                    "options": {**self.options, "num_predict": max_tokens}}
        if self.think is not None:            # thinking models (qwen3): off for fast, short grading
            req_body["think"] = self.think
        body = json.dumps(req_body).encode()
        req = urllib.request.Request(self.host + "/api/chat", data=body, headers={"Content-Type": "application/json"})
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=1800) as r:
            d = json.loads(r.read())
        return Reply(text=d["message"]["content"], input_tokens=d.get("prompt_eval_count", 0),
                     output_tokens=d.get("eval_count", 0), seconds=time.perf_counter() - t0, model=self.model)


ANSWER_SYSTEM = ("You are a helpful assistant with memory of past conversations with this user. "
                 "Answer the question using the conversation history provided. Be brief: one sentence or a short phrase. "
                 "If the history does not contain the answer, say you don't know.")


def build_prompt(q, kept: list) -> str:
    by_session: dict = {}
    for it in sorted(kept, key=lambda it: (it.ts or 0.0, it.turn or 0)):
        by_session.setdefault((it.ts or 0.0, it.meta["session"]), []).append(it)
    parts = []
    for (_, sid), its in sorted(by_session.items()):
        lines = [f"### Session on {its[0].meta['date']}"]
        lines += [f"{it.role}: {it.text}" for it in its]
        parts.append("\n".join(lines))
    history = "\n\n".join(parts) if parts else "(no history selected)"
    return f"Conversation history:\n\n{history}\n\nCurrent date: {q.date}\nQuestion: {q.question}\nAnswer:"


def _norm(s: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(s).lower()))


def contains_answer(reply: str, answer: str) -> float:
    """Proxy grade: 1 if the normalised gold answer appears in the reply. Underestimates
    (paraphrases fail) and is meaningless for abstention and long-form answers."""
    a, r = _norm(answer), _norm(reply)
    return 1.0 if a and a in r else 0.0


JUDGE_SYSTEM = ("You grade answers to questions about a user's chat history. Think briefly, then end with a "
                "final line that is exactly 'Verdict: yes' or 'Verdict: no'.")
VERDICT = re.compile(r"verdict\W*(yes|no|a|b|tie)\b", re.I)


def verdict(text: str):
    """Last 'Verdict: ...' in a judge reply (reasoning text before it is ignored)."""
    m = VERDICT.findall(re.sub(r"<think>.*?</think>", "", text or "", flags=re.S))
    return m[-1].lower() if m else None


def judge_prompt(q, reply: str) -> str:
    if q.abstention:
        return (f"Question: {q.question}\nExplanation of why it cannot be answered: {q.answer}\nModel response: {reply}\n\n"
                "Does the model correctly say the question cannot be answered (or that it doesn't know)?")
    return (f"Question: {q.question}\nCorrect answer: {q.answer}\nModel response: {reply}\n\n"
            "Is the model response correct? It is correct if it contains the correct answer or an equivalent; "
            "extra detail is fine, but a wrong or missing answer is not.")


def judge(backend, q, reply: str):
    """Blind: the judge sees the question, the gold answer and one response, never the strategy."""
    out = backend.complete(JUDGE_SYSTEM, [{"role": "user", "content": judge_prompt(q, reply)}], max_tokens=900)
    v = verdict(out.text)
    return 1.0 if v == "yes" else 0.0 if v == "no" else None
