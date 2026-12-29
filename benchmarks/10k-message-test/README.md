# 10,000-message test: check it, then run it yourself

Every script, the chat, every answer and every verdict of the Salience 10,000-message test. You can check our numbers
for free in a few seconds, or run the whole test again with your own Claude Code.

## What the test is

One long project chat, the kind an AI coding assistant gets after months of work:

- **10,000 messages**, about 1.8M tokens by the chars/4 estimate (about 3M real model tokens). It fits no context window.
- **12 settings**, each set early and changed 1 to 3 times (24 changes in all; one is changed back later), plus
  6 rejected proposals, so a value can be in the chat without ever being in force.
- **40 fact questions** spread over the chat. Each answer is graded against the values in force *at that message*.
- The replies in the history come from templates (10,000 real model replies would cost far more than the test), and
  many of them repeat the settings in force when they were written. After a change, the chat holds many old copies of
  the old value. That is what makes long chats hard.

Each strategy gets the same model (Claude Sonnet), the same system prompt and about 50K tokens of context per answer,
except "newest only", which gets 180K. Every call is stateless, with prompt caching off. A blind judge (Claude Opus)
grades each answer without knowing which strategy wrote it.

## Results (from the files in `runs/`)

| Strategy | Fully correct | Facts present | Outdated value stated as current | Cost of 40 answers* |
|---|---|---|---|---|
| Newest 180K tokens only | **8** / 40 | 60 / 101 | 0 | $14.86 |
| Running summary + newest messages | **39** / 40 | 100 / 101 | 1 | $3.82 + $7.67 summary refreshes |
| Salience, 50K | **36** / 40 | 98 / 101 | 0 | $4.28 |
| Salience improved (meaning search + marked decisions) | **38** / 40 | 101 / 101 | 0 | $4.02 |
| Salience improved, fresh chat (new seed), strict answer rule | **38** / 40 | 101 / 101 | 0 | $4.02 |

\* List price from the token counts ($2 in / $10 out per million tokens), no caching.

Read it straight:

- **Trimming fails.** Keeping only the newest messages lost most decisions made early in the chat.
- **Salience and a running summary are close on accuracy.** The summary got one more answer right. It also stated one
  outdated value as current and called the new value a mistake. Salience never did that.
- **The improvement isn't free of trade-offs.** Meaning search plus marked decisions fixed 4 answers and broke 2 that
  default Salience had right (messages 3000 and 7000): net +2.
- **No cost win against the summary here.** The $7.67 of summary refreshes is paid once however many questions are
  asked. With a question at every message, both cost about the same per answer. With prompt caching on, a long chat
  can also get cheaper per answer, so don't read these costs as a saving claim.
- One chat, one run per strategy, templated replies (easy to summarise, which may favour the summary). Differences of
  1 to 2 answers are within run-to-run noise.

## What you get beyond the score

A summary rewrites your history into its own words. You can't see what it dropped, and fixing it means waiting for
the next refresh. Salience keeps your real messages and picks from them for each question, so:

- you can see what was sent and why (every item has its score and factors; `mem.explain(item_id)`);
- you can **mark what matters**, and the mark stays for every later question;
- keeping the memory up to date costs no model calls; the scoring runs on your machine.

### How the memory keeps improving: feedback

Salience keeps a boost per item. Tell it which items were useful and it prefers them from then on:

```python
from salience import Salience

mem = Salience(budget_tokens=28_000)
item = mem.write("Change: perp max leverage goes from 3x down to 2x.", role="user")

# 1. Mark what matters: a "remember this" click, or an app rule such as "the assistant confirmed a decision".
for _ in range(3):
    mem.feedback(item.id, True)          # +0.1 each, at most +0.3

# 2. Close the loop after each answer: items the model used gain, items it ignored lose a little.
sel = mem.select("What's the perp leverage cap?")
reply = ask_your_model(sel)              # your model call
for s in sel.kept:
    mem.feedback(s.item.id, used=s.item.text[:40] in reply)   # use your own "was it used" check
```

The boost raises the item's **affinity** factor. Keep `mem.boosts` with your data, so the improvement carries across
sessions. Every scored item carries a `params_hash` that includes the boosts, so you can always tell which settings made it.

See it on the 10K chat (free, no model calls, about 3 minutes):

```
python improve_demo.py
Question at message 8750: Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any?
Decision: New venue: Raydium LaunchLab as a third Curve venue, same band and volume-cap rules.

before marking         salience 0.042   rank  5058 of 17430   picked: no
                       factors {... 'affinity': 0.3 ...}
after marking (+0.3)   salience 0.044   rank  4776 of 17430   picked: yes
                       factors {... 'affinity': 0.6 ...}
```

Marking moved this decision from left out to picked. In the full test (marking plus meaning search), the answer to
that question went from wrong to right. To be exact about what we measured:

- **Measured:** marking every confirmed decision (`--mark-decisions`) together with meaning search (`--embed`) took
  Salience from 36 to 38 of 40.
- **Marking alone is a small push.** Offline, it changed a few picks per question (at message 8750, 18 → 19 of the
  36 confirmed decisions were picked). Most of the gain came from meaning search.
- **Not measured yet:** the automatic used/unused loop over many answers. It is in the SDK; this test doesn't run it.

## Vector search

`--arm vector` is plain vector search, the usual RAG baseline: the chunks most similar to the question
(all-MiniLM-L6-v2 cosine), up to the same 50K tokens, shown in chat order. It has no recency, importance or feedback.
**We haven't run it yet.** The results will be added here, and anyone can run it today (commands below).

Salience's `--embed` setting uses the same MiniLM vectors, but only as one factor next to recency, importance,
decisions and feedback.

## Check our numbers (free, seconds)

Needs Python 3.9 or newer. Nothing to install for these steps.

```
git clone https://github.com/Salienceprotocol/salience-management
cd salience-management/benchmarks/10k-message-test
python make_chat.py              # writes chat-10k.json (deterministic, seed 10010)
python make_chat_fresh.py        # writes chat-10k-fresh.json (seed 24122)
python score.py --check-chat     # proves your chats are the ones we tested
python score.py                  # the tables above, from runs/
python improve_demo.py           # the feedback demo
```

## Run it yourself (costs model usage)

You need the Claude Code CLI, signed in with your plan or an API key
(set `CLAUDE_BIN` if `claude` is not on your PATH). For `--embed` and `--arm vector`:
`pip install onnxruntime "tokenizers<1" numpy`, then `python fetch_minilm.py` (downloads the MiniLM model from Hugging Face).

Try 2 questions first:

```
python run_10k.py --arm salience --limit 2 --tag=-try
```

The full runs (40 answers each, around 2M input tokens; newest-only about 7M):

```
python run_10k.py --arm recent --real-k 180000 --tag=-mine
python run_10k.py --arm summary --tag=-mine               # also 39 summary refreshes (about 3.2M tokens)
python run_10k.py --arm salience --tag=-mine
python run_10k.py --arm salience --embed --mark-decisions --tag=-plus-mine
python run_10k.py --arm vector --tag=-mine
python judge.py --tag=-mine --arms recent=recent-mine.jsonl summary=summary-mine.jsonl salience=salience-mine.jsonl vector=vector-mine.jsonl
```

Runs are resumable: start the same command again and it continues. Our own files in `runs/` are named without a tag
(`salience.jsonl`, `judge-10k.jsonl`, ...). Models change, so expect your numbers to differ a little from ours.

## Files

| File | What it does |
|---|---|
| `make_chat.py`, `make_chat_fresh.py` | Generate the chats (no model calls) |
| `run_10k.py` | Answer the 40 questions with one strategy |
| `judge.py` | Blind grading with Claude Opus |
| `score.py` | Tables from `runs/`, and the chat check |
| `improve_demo.py` | Feedback demo, no model calls |
| `common.py` | The model call (Claude Code CLI), prompts |
| `minilm.py`, `fetch_minilm.py` | Meaning search for `--embed` and `--arm vector` |
| `runs/` | Our answers (`*.jsonl`), summary refreshes (`summaries.jsonl`) and verdicts (`judge-*.jsonl`) |

The chat is generated and invented: no real people, wallets or funds. The scripts never sign or send a transaction.
The project in the chat had a working name when we ran the test; this public copy uses neutral words instead, and
`score.py --check-chat` compares against this public copy. The full write-up is in
[docs/test-results](../../docs/test-results/10k-message-test.md).
