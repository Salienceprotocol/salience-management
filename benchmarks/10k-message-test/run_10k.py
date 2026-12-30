"""10,000-message test: answer the 40 fact questions of chat-10k.json with one context strategy.
(--script chat-100k.json runs the 100,000-message test with 120 different questions the same way.)
The whole chat (about 3 million real tokens) fits no context window, so every strategy has to choose:
  --arm recent    the newest messages that fit in --real-k real tokens (what a trimming chat app keeps)
  --arm summary   a running summary (refreshed every --block messages by the same model, those calls are counted)
                  plus the newest messages, together within --real-k real tokens (what "compaction" does)
  --arm salience  Salience scores the whole history up to the question and picks up to --real-k real tokens
                  options: --embed (MiniLM meaning search), --mark-decisions (feedback on confirmed decisions)
  --arm vector    plain vector search: the chunks most similar to the question (MiniLM cosine), up to --real-k
                  real tokens, shown in chat order. No recency, no feedback. Our run: 31 of 40.
History = every message before the question. Earlier questions are not part of it.
Every call is stateless, prompt caching off. Results: runs/<arm><tag>.jsonl, one line per answer. Resumable.
Usage: python run_10k.py --arm salience --embed --mark-decisions --tag=-plus [--limit 2] [--model sonnet]"""
import argparse, json, os, time
from common import HERE, call, fmt, Salience, split_chunks, est_tokens, SUMMARY_SYSTEM, SYSTEM

STRICT = (" Answer only from the conversation shown above. Do not add numbers, details or claims that are not in it; "
          "if something is not there, say so.")
FULL = (" Before you answer, find every decision, rule and current value in the conversation that bears on the question "
        "and state each one in full, not just part of it. When a value was changed, give only the latest one as current. "
        "If something was never decided, say it was not decided.")
REAL_PER_EST = float(os.environ.get("REAL_PER_EST", "1.75"))   # real model tokens per chars/4 estimate (measured)
OUT = os.path.join(HERE, "runs")
DECISION_REPLY = "Noted. I'll use this from now on"           # how the assistant confirms a decision in this chat


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", choices=["salience", "recent", "summary", "vector"], required=True)
    ap.add_argument("--script", default="chat-10k.json")
    ap.add_argument("--real-k", type=int, default=50_000)
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--block", type=int, default=250, help="summary arm: messages per summary refresh")
    ap.add_argument("--limit", type=int, default=0, help="stop after this many questions (a cheap trial run)")
    ap.add_argument("--tag", default="")
    ap.add_argument("--embed", action="store_true", help="salience arm: add MiniLM meaning search (minilm.py)")
    ap.add_argument("--mark-decisions", action="store_true",
                    help="salience arm: mark a user message important (feedback, +0.3) when the reply confirms it as a decision")
    ap.add_argument("--strict", action="store_true", help="add the strict answer rule to the system prompt")
    ap.add_argument("--strict-full", action="store_true",
                    help="the strict rule plus: state every decision and rule that applies, in full, latest values only")
    ap.add_argument("--summaries", help="summary arm: reuse the refreshes in runs/<file> (they don't depend on the answer rule)")
    ap.add_argument("--emb-cache", default="minilm-cache.pkl", help="file in runs/ that caches MiniLM vectors")
    a = ap.parse_args()
    answer_system = SYSTEM + (STRICT if a.strict or a.strict_full else "") + (FULL if a.strict_full else "")
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(HERE, a.script)
    if not os.path.exists(path):
        raise SystemExit(f"{a.script} is missing: run python make_chat.py first (make_chat_fresh.py for the fresh chat)")
    script = json.load(open(path, encoding="utf-8"))
    out = os.path.join(OUT, f"{a.arm}{a.tag}.jsonl")
    done = {json.loads(l)["turn"] for l in open(out, encoding="utf-8")} if os.path.exists(out) else set()
    sum_file = os.path.join(OUT, a.summaries or f"summaries{a.tag}.jsonl")
    sums = {json.loads(l)["upto"]: json.loads(l) for l in open(sum_file, encoding="utf-8")} if os.path.exists(sum_file) else {}
    cap = int(a.real_k / REAL_PER_EST)

    emb = None
    if a.embed or a.arm == "vector":
        from minilm import MiniLM
        emb = MiniLM(os.path.join(OUT, a.emb_cache))
    mem = Salience(budget_tokens=cap, embedder=emb if a.embed else None)
    mem.pin_last = 4
    hist = []                      # (turn, role, text)
    chunks = []                    # vector arm: (turn, role, text)
    summary, sum_upto = "", 0      # summary covers history messages with turn <= sum_upto
    asked = 0
    for t in script["turns"]:
        if not t.get("probe"):
            for role, text in (("user", t["text"]), ("assistant", t["reply"])):
                hist.append((t["id"], role, text))
                if a.arm == "salience":
                    for ch in split_chunks(text, 350):
                        it = mem.write(ch, role=role)
                        # The assistant confirmed this message as a decision: mark it (what a "remember this" click does).
                        if a.mark_decisions and role == "user" and t["reply"].startswith(DECISION_REPLY):
                            for _ in range(3):
                                mem.feedback(it.id, True)
                elif a.arm == "vector":
                    chunks.extend((t["id"], role, ch) for ch in split_chunks(text, 350))
            continue
        T = t["id"]
        if a.arm == "summary":     # bring the summary up to the last full block before T
            while sum_upto + a.block < T:
                upto = sum_upto + a.block
                if upto in sums:
                    summary = sums[upto]["reply"]
                else:
                    block = [(r, x) for (tt, r, x) in hist if sum_upto < tt <= upto]
                    prompt = ("Current summary of the project conversation so far:\n\n" + (summary or "(empty: this is the start)") +
                              f"\n\n---\nNext {a.block} messages of the conversation:\n\n" + fmt(block) +
                              "\n\n---\nWrite the updated summary. Keep every decision and setting with its CURRENT value, and say "
                              "when one was changed. Drop routine chatter. At most 1,200 words.")
                    r = call(prompt, a.model, system=SUMMARY_SYSTEM)
                    summary = r["reply"]
                    rec = {"kind": "summary", "upto": upto, "model": a.model, **r}
                    with open(sum_file, "a", encoding="utf-8") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    sums[upto] = rec
                    print(f"[summary] up to {upto}: in {r['input_tokens']:,} out {r['output_tokens']}", flush=True)
                sum_upto = upto
        if T in done:
            asked += 1
            if a.limit and asked >= a.limit: break
            continue
        t0 = time.time()
        if a.arm == "salience":
            sel = mem.select(t["text"])
            kept = sorted(sel.kept, key=lambda s: s.item.turn)
            body = ("Earlier in this conversation (the parts relevant to this message; the rest is omitted):\n\n"
                    + fmt([(s.item.role, s.item.text) for s in kept]))
            n_items = len(kept)
        elif a.arm == "vector":
            import numpy as np
            q = np.array(emb.embed([t["text"]])[0], dtype=np.float32)
            vecs = np.array(emb.embed([x for _, _, x in chunks]), dtype=np.float32)
            used, pick = 0, []
            for i in np.argsort(-(vecs @ q)):          # vectors are normalised, so the dot product is cosine similarity
                i = int(i)
                n = est_tokens(chunks[i][2])
                if used + n > cap:
                    continue
                pick.append(i); used += n
            pick.sort()
            body = ("Earlier in this conversation (the parts most similar to this message; the rest is omitted):\n\n"
                    + fmt([(chunks[i][1], chunks[i][2]) for i in pick]))
            n_items = len(pick)
        else:
            room = cap - (est_tokens(summary) if a.arm == "summary" else 0)
            pool = [(r, x) for (tt, r, x) in hist if tt > sum_upto] if a.arm == "summary" else [(r, x) for (_, r, x) in hist]
            used, recent = 0, []
            for r, x in reversed(pool):
                if used + est_tokens(x) > room:
                    break
                recent.insert(0, (r, x)); used += est_tokens(x)
            n_items = len(recent)
            if a.arm == "summary":
                body = ("Summary of the earlier conversation:\n\n" + summary +
                        "\n\n---\nThe most recent messages:\n\n" + fmt(recent))
            else:
                body = "Earlier in this conversation (the most recent part; older messages did not fit):\n\n" + fmt(recent)
        pick_s = round(time.time() - t0, 1)
        prompt = body + "\n\n---\n" + f"New message from the founder:\n{t['text']}"
        r = call(prompt, a.model, system=answer_system)
        rec = {"kind": "turn", "turn": T, "probe": True, "arm": f"{a.arm}{a.tag}", "model": a.model, "user": t["text"],
               "items": n_items, "history_messages": len(hist), "history_tokens_est": sum(est_tokens(x) for _, _, x in hist),
               "context_tokens_est": est_tokens(prompt), "pick_seconds": pick_s, "strict": "full" if a.strict_full else a.strict, **r}
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"[{a.arm}] {T:5d}: {n_items} items, est {est_tokens(prompt):,}, model in {r['input_tokens']:,}, pick {pick_s}s", flush=True)
        asked += 1
        if a.limit and asked >= a.limit:
            break


if __name__ == "__main__":
    main()
