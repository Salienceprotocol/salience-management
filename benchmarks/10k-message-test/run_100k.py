"""100,000-message test, one question at a time, with a fallback AI.

For each of the 120 questions of chat-100k.json, in chat order:
  1. every strategy picks its context (newest messages, running summary, vector search, Salience, Salience improved);
  2. one AI answers with each context twice: the plain answer rule (as in the 10K test) and the strict rule
     (only what's in the chat; every decision and rule that applies, in full; latest values only);
  3. one judge AI grades all 10 answers, 3 times each; the majority counts.
A question is finished by ONE answering AI and ONE judge before the next starts, so every question compares the
strategies fairly. If the first AI's account runs out of credit (DeepSeek answers HTTP 402), the half-done question is
thrown away and it and every later question are done by the fallback AI (default: ChatGPT through your Codex sign-in).
The results file records which AI answered and judged each question; score_100k.py reports them.

Resumable: run it again and it continues after the last finished question.
Usage: python run_100k.py [--answer deepseek-flash] [--judge deepseek-v4-pro] [--fallback codex:gpt-6.3-astra] [--limit N]"""
import argparse, json, os, random, threading, time
from concurrent.futures import ThreadPoolExecutor

from common import HERE, OutOfCredit, Salience, SUMMARY_SYSTEM, SYSTEM, ask_json, call, est_tokens, fmt, split_chunks
from judge import judge_prompt, majority
from run_10k import DECISION_REPLY, FULL, REAL_PER_EST, STRICT

OUT = os.path.join(HERE, "runs")
ARMS = ["recent", "summary", "vector", "salience", "salience-plus"]
RULES = {"plain": SYSTEM, "strict": SYSTEM + STRICT + FULL}


class Models:
    """Which AI answers and judges now. Moves to the fallback for good when an account runs out of credit."""

    def __init__(self, stages, state_file):
        self.stages, self.file, self.lock = stages, state_file, threading.Lock()
        self.i = json.load(open(state_file))["stage"] if os.path.exists(state_file) else 0
        if self.i >= len(stages):
            raise SystemExit("Every AI in the list has run out. Add credit, then delete " + state_file)

    def now(self):
        with self.lock:
            return self.stages[self.i]

    def out_of_credit(self, stage, why):
        with self.lock:
            if self.i == stage:                   # several threads can hit it at once: move on only once
                self.i += 1
                json.dump({"stage": self.i, "why": str(why)[:300], "at": time.strftime("%Y-%m-%d %H:%M:%S")}, open(self.file, "w"))
                if self.i >= len(self.stages):
                    raise SystemExit(f"Out of credit and no fallback left: {why}")
                print(f"\n*** {why}\n*** switching to answer={self.stages[self.i][0]} judge={self.stages[self.i][1]}\n", flush=True)


class Summaries(threading.Thread):
    """Refreshes the running summary every `block` messages, ahead of the questions, in its own thread."""

    def __init__(self, script, models, block, last_turn, tag=""):
        super().__init__(daemon=True)
        self.models, self.block, self.last = models, block, last_turn
        self.file = os.path.join(OUT, f"summaries-q100k{tag}.jsonl")
        self.done = {json.loads(l)["upto"]: json.loads(l) for l in open(self.file, encoding="utf-8")} if os.path.exists(self.file) else {}
        self.msgs = [(t["id"], r, x) for t in script["turns"] if not t.get("probe") for r, x in (("user", t["text"]), ("assistant", t["reply"]))]
        self.cv, self.error = threading.Condition(), None

    def run(self):
        try:
            summary, upto = "", 0
            while upto + self.block < self.last:
                nxt = upto + self.block
                if nxt not in self.done:
                    block = [(r, x) for (tt, r, x) in self.msgs if upto < tt <= nxt]
                    prompt = ("Current summary of the project conversation so far:\n\n" + (summary or "(empty: this is the start)") +
                              f"\n\n---\nNext {self.block} messages of the conversation:\n\n" + fmt(block) +
                              "\n\n---\nWrite the updated summary. Keep every decision and setting with its CURRENT value, and say "
                              "when one was changed. Drop routine chatter. At most 1,200 words.")
                    while True:
                        stage = self.models.i
                        model = self.models.now()[0]
                        try:
                            r = call(prompt, model, system=SUMMARY_SYSTEM)
                            break
                        except OutOfCredit as e:
                            self.models.out_of_credit(stage, e)
                    rec = {"kind": "summary", "upto": nxt, "model": model, **r}
                    with open(self.file, "a", encoding="utf-8") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    with self.cv:
                        self.done[nxt] = rec
                        self.cv.notify_all()
                summary, upto = self.done[nxt]["reply"], nxt
        except BaseException as e:               # surface to the main loop instead of hanging it
            self.error = e
            with self.cv:
                self.cv.notify_all()

    def get(self, upto):
        if upto <= 0:
            return "", []
        with self.cv:
            while upto not in self.done:
                if self.error:
                    raise RuntimeError(f"summary thread stopped: {self.error}")
                self.cv.wait(30)
        return self.done[upto]["reply"], sorted({self.done[u]["model"] for u in range(self.block, upto + 1, self.block)})


def parallel(jobs, workers):
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {k: ex.submit(f) for k, f in jobs.items()}
        return {k: f.result() for k, f in futs.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", default="chat-100k.json")
    ap.add_argument("--answer", default="deepseek-flash")
    ap.add_argument("--judge", default="deepseek-v4-pro")
    ap.add_argument("--fallback", default="codex:gpt-6.3-astra", help="answers AND judges once the first account runs out")
    ap.add_argument("--votes", type=int, default=3)
    ap.add_argument("--real-k", type=int, default=50_000)
    ap.add_argument("--recent-k", type=int, default=180_000)
    ap.add_argument("--block", type=int, default=250)
    ap.add_argument("--emb-cache", default="minilm-cache-100k.pkl")
    ap.add_argument("--limit", type=int, default=0, help="stop after this many new questions (a trial)")
    ap.add_argument("--tag", default="", help="results file runs/q100k<tag>.jsonl (and its summaries and state files)")
    a = ap.parse_args()
    script = json.load(open(os.path.join(HERE, a.script), encoding="utf-8"))
    out = os.path.join(OUT, f"q100k{a.tag}.jsonl")
    done = {json.loads(l)["turn"] for l in open(out, encoding="utf-8")} if os.path.exists(out) else set()
    models = Models([(a.answer, a.judge), (a.fallback, a.fallback)], os.path.join(OUT, f"q100k{a.tag}-models.json"))
    probes = [t["id"] for t in script["turns"] if t.get("probe")]
    summ = Summaries(script, models, a.block, max(probes), a.tag)
    summ.start()

    from minilm import MiniLM
    import numpy as np
    emb = MiniLM(os.path.join(OUT, a.emb_cache))
    cap, rcap = int(a.real_k / REAL_PER_EST), int(a.recent_k / REAL_PER_EST)
    sal = Salience(budget_tokens=cap); sal.pin_last = 4
    salp = Salience(budget_tokens=cap, embedder=emb); salp.pin_last = 4
    hist, chunks, vecs, mat = [], [], [], None
    new = 0
    t_start = time.time()
    for t in script["turns"]:
        if not t.get("probe"):
            for role, text in (("user", t["text"]), ("assistant", t["reply"])):
                hist.append((t["id"], role, text))
                for ch in split_chunks(text, 350):
                    sal.write(ch, role=role)
                    it = salp.write(ch, role=role)
                    if role == "user" and t["reply"].startswith(DECISION_REPLY):
                        for _ in range(3):
                            salp.feedback(it.id, True)
                    chunks.append((role, ch))
            continue
        T = t["id"]
        if T in done:
            continue
        q = t["text"]
        chk = script["checks"][str(T)]
        t0 = time.time()
        # ---- contexts (the same for both answer rules)
        bodies, items = {}, {}
        used, recent = 0, []
        for r, x in (lambda h: reversed([(r, x) for (_, r, x) in h]))(hist):
            if used + est_tokens(x) > rcap:
                break
            recent.insert(0, (r, x)); used += est_tokens(x)
        bodies["recent"] = "Earlier in this conversation (the most recent part; older messages did not fit):\n\n" + fmt(recent)
        items["recent"] = len(recent)
        sum_upto = ((T - 1) // a.block) * a.block
        summary, sum_models = summ.get(sum_upto)
        room, used, tail = cap - est_tokens(summary), 0, []
        for r, x in reversed([(r, x) for (tt, r, x) in hist if tt > sum_upto]):
            if used + est_tokens(x) > room:
                break
            tail.insert(0, (r, x)); used += est_tokens(x)
        bodies["summary"] = "Summary of the earlier conversation:\n\n" + summary + "\n\n---\nThe most recent messages:\n\n" + fmt(tail)
        items["summary"] = len(tail)
        if len(vecs) < len(chunks):
            fresh = np.array(emb.embed([c for _, c in chunks[len(vecs):]]), dtype=np.float32)
            vecs.extend(range(len(fresh)))           # only the count matters; the vectors live in mat
            mat = fresh if mat is None else np.vstack([mat, fresh])
        qv = np.array(emb.embed([q])[0], dtype=np.float32)
        used, pick = 0, []
        for i in np.argsort(-(mat @ qv)):
            i = int(i)
            n = est_tokens(chunks[i][1])
            if used + n > cap:
                continue
            pick.append(i); used += n
        pick.sort()
        bodies["vector"] = "Earlier in this conversation (the parts most similar to this message; the rest is omitted):\n\n" + \
            fmt([chunks[i] for i in pick])
        items["vector"] = len(pick)
        for name, mem in (("salience", sal), ("salience-plus", salp)):
            kept = sorted(mem.select(q).kept, key=lambda s: s.item.turn)
            bodies[name] = ("Earlier in this conversation (the parts relevant to this message; the rest is omitted):\n\n"
                            + fmt([(s.item.role, s.item.text) for s in kept]))
            items[name] = len(kept)
        pick_s = round(time.time() - t0, 1)
        prompts = {arm: bodies[arm] + "\n\n---\n" + f"New message from the founder:\n{q}" for arm in ARMS}
        # ---- answer and judge with one AI pair; on "out of credit", redo the whole question with the fallback
        while True:
            stage = models.i
            am, jm = models.now()
            workers = 2 if am.startswith("codex") else 10
            try:
                ans = parallel({f"{arm}|{rule}": (lambda arm=arm, rule=rule: call(prompts[arm], am, system=RULES[rule]))
                                for arm in ARMS for rule in RULES}, workers)
                keys = list(ans)
                jobs = {(k, v): (lambda k=k: ask_json(judge_prompt(q, chk, ans[k]["reply"]), jm)) for k in keys for v in range(a.votes)}
                order = list(jobs)
                random.Random(T).shuffle(order)       # mixed order: the judge never sees one strategy's answers in a row
                got = parallel({j: jobs[j] for j in order}, 2 if jm.startswith("codex") else 10)
                break
            except OutOfCredit as e:
                models.out_of_credit(stage, e)
        verdicts = {}
        for k in keys:
            votes = [got[(k, v)][0] for v in range(a.votes)]
            verdicts[k] = {**majority(votes, len(chk["must"])), "votes": votes}
        rec = {"turn": T, "kind": script.get("kinds", {}).get(str(T)), "question": q, "answer_model": am, "judge_model": jm,
               "summary_models": sum_models, "pick_seconds": pick_s, "history_messages": len(hist),
               "items": items, "context_tokens_est": {arm: est_tokens(p) for arm, p in prompts.items()},
               "answers": {k: {x: ans[k][x] for x in ("reply", "input_tokens", "output_tokens", "seconds")} for k in keys},
               "verdicts": verdicts, "judge_cost_usd": round(sum(got[j][1] or 0 for j in got), 4)}
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        ok = " ".join(f"{k.split('|')[0][:8]}{'*' if k.endswith('strict') else ''}={'Y' if verdicts[k]['correct'] else 'n'}" for k in keys)
        print(f"[{len(done) + new + 1}/120] {T}: {am} / {jm}  pick {pick_s}s  total {time.time() - t0:.0f}s  {ok}", flush=True)
        new += 1
        if a.limit and new >= a.limit:
            break
    emb.save()
    print(f"done: {new} questions this run, {time.time() - t_start:.0f}s")


if __name__ == "__main__":
    main()
