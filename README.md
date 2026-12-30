# salience-management

The research core and Python SDK of Salience Protocol (formula **0.2.1**, params hash `eae99eb0e6a6`), and its first
user touchpoint: **`salience-replay`**. **Live, version 0.2.1**, Apache-2.0. The normative specification, including
conformance test vectors and security considerations, is `SALIENCE-PROTOCOL.md` (sections 21–24).

## Install

Python 3.9+, no dependencies. Install from [PyPI](https://pypi.org/project/salience-management/):

```
pip install salience-management
```

Or the latest source from GitHub: `pip install "git+https://github.com/Salienceprotocol/salience-management.git"`.

Quickstart:

```python
from salience import Salience

mem = Salience(budget_tokens=2000)           # history budget per request
mem.write("We migrated to Postgres 16 last week.", role="user")
mem.write("Noted. I'll use PG16 syntax from now on.", role="assistant")

ctx = mem.select("Which Postgres version are we on?")
for s in ctx.kept:
    print(s.item.role, s.item.text)
```

Docs: the Salience Protocol website (Docs page). Coding-agent memory for Claude Code: [salience-agent](https://github.com/Salienceprotocol/salience-agent).

> **Status of the evidence.** The pre-registered gate — beat the best vector-RAG baseline by **≥ 5 points** at an equal
> token budget — is **not yet met**. Held-out LongMemEval results are +3.5 / +4.4 / +3.6 points of answer-turn recall
> over BM25 keyword search at 2k / 4k / 8k tokens, and the vector-RAG baseline has not been run yet.

## Test results: one long project chat (December 2026)

A 1,000-message chat about building a Solana app, with 12 decisions changed along the way, then 33 questions
(21 fact checks, 12 code tasks), graded blind by Claude Opus. Same model on both sides of each comparison.
Costs are list prices computed from tokens read (cache reads and writes included).

| Comparison | Accuracy (facts fully correct, of 21) | Context per answer | Cost |
|---|---|---|---|
| **Claude Haiku 5.5:** whole chat (cached) vs Salience 50K pick | 16 vs **18** | 345K vs **47K** tokens | $0.021 vs **$0.006** per answer (plus $0.80 once to build the whole-chat cache) |
| **Claude Sonnet 5.5:** whole chat (cached) vs Salience 50K pick | 20 vs **20** | 345K vs **47K** tokens | $3.74 vs **$3.43** for the 33 questions, including building the cache once ($0.043 vs $0.104 per answer) |
| **Full run, message by message (Sonnet 5.5):** Claude Code with its own automatic summarising vs Salience with a small 14–24K pick | **17** vs 11 | 181.3M vs **19.5M** tokens read in total (−89%) | $29.21 vs **$23.68** (−19%) |

What this shows and doesn't:
- A 50K pick matched reading the whole chat on Sonnet and beat it on Haiku, from about a seventh of the text.
- Haiku 5.5 prices prompts over 100K tokens 5x higher; a Salience pick stays under that line, which is most of the
  Haiku saving.
- On Sonnet, a warm cache makes the whole chat cheaper per answer; past about 38 questions it is cheaper in total.
  A cache-friendly 50K pick is the next test.
- The small 14–24K pick was much cheaper over the full run but missed facts (11 vs 17).
- One chat, one run per setup. Differences of 1–2 answers are within run-to-run noise.

### 10,000-message chat (about 2.9M tokens, 40 fact questions, Sonnet 5.5, blind Opus judge)

| Setup | Fully correct (of 40) | Cost (list price, no caching) |
|---|---|---|
| Newest 180K tokens only | 8 | $14.86 |
| Plain vector search, 50K (MiniLM) | 31 | $4.06 |
| Salience 50K pick | 36 (38 with meaning search + marked decisions) | $4.28 |
| Running summary + recent messages | **39** | $11.49 ($7.67 of it for summary refreshes, paid once) |

Trimming fails at this size, and plain vector search (31) forgot ground rules and picked up old values. The running
summary was the most accurate; Salience was close but not better, and
there is no cost win against the summary per answer. The assistant replies in this chat are templates, not real model
replies.

### 100,000-message chat (about 18M tokens, 120 different questions, DeepSeek V4.1 Flash, 3-vote DeepSeek V4 Pro judge)

| Setup | Fully correct (of 120) | Cost of 120 answers (list price, no caching) |
|---|---|---|
| Newest messages only | 63 | $2.06 |
| Plain vector search, 50K (MiniLM) | 107 | $0.58 |
| Salience 0.2.2, 50K pick | **117** (117 with meaning search + marked decisions) | **$0.59** |
| Running summary + recent messages | **117** | $4.52 ($4.08 of it for 398 summary rewrites) |

Salience tied the running summary and cost about a seventh as much here, because it picks on the PC while the summary
needs an AI call every 250 messages. With a strict answer rule: summary 118, Salience improved 118, Salience 116. The
summary is cheaper only when a chat gets thousands of questions. Plain vector search gave outdated values as current 7
times; Salience never did. SDK 0.2.2 (on GitHub, not yet on PyPI) picks in 18–29 s at this size.

Full method, every question and every verdict: [docs/test-results/](docs/test-results/README.md).
Run the 10,000- and 100,000-message tests yourself, or check our numbers for free: [benchmarks/10k-message-test/](benchmarks/10k-message-test/README.md).

A developer points it at a sample of their own LLM logs. It shows, in shadow mode, what a salience-selected context
would contain instead of the full history:
- how many tokens it would save
- what it would drop, and why
- duplicate and prompt-injection items it found
- optionally, whether answer quality holds

Nothing in their system changes, and projection mode uploads nothing.

```
python -m salience.replay sample examples/sample_logs.jsonl            # synthetic logs to try it
python -m salience.replay run examples/sample_logs.jsonl --budget 2000 --open
python -m salience.replay run my_logs.jsonl --budget 2000 --quality 50 --judge-model <other-family-model>  # + quality (API calls)
python -m unittest discover -s tests -v                                 # 50 tests
python conformance/check_vectors.py                                     # conformance vectors (14 cases)
```

**Requirements:**
- Python 3.9+; the core and projection mode need no packages.
- The quality check needs `pip install anthropic` (Python 3.10+ for the current 1.x SDK) and credentials:
  `ant auth login`, or `ANTHROPIC_API_KEY`.

## Folders

```
salience/
  params.py        parameters (formula 0.2.1): weights, half-lives, risk and selection settings, params hash
  text.py          words, light stemming, entities, token estimate, near-duplicate fingerprints, chunking
  features.py      Tier 1 features: relevance, importance, actionability, affinity, persistence, decay, confidence
  risk.py          prompt injection, manipulation and instruction-like patterns, weighted by where the text came
                   from (a heuristic filter, not a security boundary)
  score.py         Item → Scored with salience, confidence and risk reported separately, plus per-factor notes
  select.py        selection under a token budget with a redundancy penalty; baselines: recent, full
  __init__.py      preview of the five-call API: write / select / explain / feedback / report
  examples_data.py synthetic developer-assistant logs with labelled evidence (fictional)
  replay/          loaders (OpenAI- and Anthropic-style JSONL), projection run, quality check, HTML report, CLI
  bench/           SalienceBench Phase 1 harness: LongMemEval loader, baselines, Layer 1 metrics, Layer 2 QA pilot
data/              local downloads only (datasets, GGUF models, embedding cache). Never commit or redistribute.
examples/          synthetic sample_logs.jsonl and the report generated from it (not shipped in the package)
conformance/       vectors-0.2.1.json (expected outputs), make_vectors.py, check_vectors.py
scripts/           release_check.py: scan what would be published for personal paths, e-mails, keys, private words
tests/             unit tests (standard library unittest)
```

## How a request is replayed

1. **Pinned:** the system prompt and the final user message (the task).
2. **Candidates:** every earlier message. Messages over about 350 tokens are split into chunks, so the relevant part
   of a long tool output can be kept without the rest.
3. **Scoring:** each candidate gets salience, confidence and risk. The six value factors are relevance, importance,
   actionability, affinity, novelty and persistence. Decay depends on the item kind (urgency) and **does not reduce
   relevance**. Token cost is used only in selection.
4. **Selection:** greedy by salience per √token, penalised for overlap with what is already selected, stopping at
   the budget. Items with risk ≥ 0.8 (injection from tool, retrieved, web or unknown roles; clear manipulation in
   external text) are never selected; near-duplicates are dropped.
5. **Comparison:** the same request with full history, and with "most recent first" at the same budget (what most
   chat apps do).
6. **Quality check (`--quality N`):**
   - The model under test answers N sampled requests three times: full, recent, and salience.
   - A judge sees the full conversation and rates the three answers blind, in shuffled order.
   - The report shows mean scores, win/tie/loss, bootstrap 95% CIs, and real input tokens and latency per arm.
   - The judge must be from a different model family: `--judge-model` is required with `--quality`, and a
     same-family judge is refused unless you pass `--allow-same-family-judge` (internal checks only; the report then
     says the result is not publishable). Only an Anthropic backend ships; add another provider by implementing
     `complete()` in `salience/replay/judge.py`.
   - Claude models use server-side refusal fallback (`fallbacks: "default"`), so a declined request is retried on a
     fallback model.

## Results on the synthetic sample logs (tooling check, not evidence)

Re-run with formula 0.2.1 (`python -m salience.replay run <logs> --budget N`; held-out logs from
`python -m salience.replay sample held.jsonl --n 200 --seed 2027`). Prompt tokens include the pinned system prompt
and task; since 0.2.0 selection fills the budget, so savings are smaller than the 0.1.x numbers published earlier.

| Logs | Budget | Prompt tokens: full → salience | Needed facts kept: most recent | Needed facts kept: salience |
|---|---|---|---|---|
| `examples/sample_logs.jsonl` (40, seed 42) | 2,000 | 4,502 → 1,885 (−58%) | 22% | 100% |
| Held-out (200, seed 2027) | 1,000 | 4,744 → 1,015 (−79%) | 2% | 100% |
| Held-out (200, seed 2027) | 500 | 4,744 → 530 (−89%) | 0% | 91% |

**The `examples/` logs and these numbers are synthetic: they check that the tool works. They are not evidence that
Salience works on real traffic.**
- The logs follow fixed templates, and three fixes (relevance exempt from decay; stemming; selection skipping
  low-value items instead of stopping at them) were made after looking at misses in the first sample. The held-out
  set uses the same templates with a different seed, so it checks stability, not generality.
- "Needed facts kept" checks whether the labelled phrases are in the context; it is a recall check, not answer
  quality. Answer quality needs `--quality`, and real evidence needs the SalienceBench runs in the pre-registration.
- Remaining misses: long log dumps where the error line's chunk scores just under the cut-off at small budgets.

## Chat history analyzer (`salience/chats.py`, `ui/chat-analyzer/`)

Upload your own chat history and see what each strategy would have sent. Accepted inputs:
- ChatGPT or Claude.ai export (`conversations.json`);
- Claude Code session transcripts (`~/.claude/projects/*/*.jsonl`);
- JSONL message logs;
- pasted "User: / Assistant:" text.

Each past question with a reply is replayed with full history, most recent, keyword search (BM25) and salience. The
score is **reply support**, a proxy: the specific details (numbers, names, identifiers) the real reply reused from
earlier in the chat, and whether each context still holds them. It is deterministic.

```
python -m salience.chats conversations.json --budget 8000 --json chat-report.json
python ui/build_chat_app.py      # copy the engine into the web app after changing the core
```

The web app runs the same Python in the browser (Pyodide), so nothing is uploaded.

**One long real Claude Code session** (39 prompts, about 121k tokens of history each, budget 8k; formula 0.2.0):

| Strategy | Reply details kept | Tokens sent |
|---|---|---|
| Most recent | 67% | 8,121 |
| Keyword search | 65% | 8,274 |
| Salience | 63% | 6,299 |

Salience minus most recent: −3.2 points, 95% CI [−8.3, +2.4]. No significant difference between strategies;
salience sends fewer tokens. It takes about 2.5 minutes, in Python or in the browser.

## SalienceBench Phase 1 harness (`salience/bench/`)

Track A of the pre-registration: LongMemEval (500 questions, about 50 past chat sessions each, answer-bearing
turns labelled). Each question is a budgeted context-selection problem: which past turns go into the prompt?

```
# data (not redistributed): https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned
#   data/longmemeval/longmemeval_s_cleaned.json   (main run, ~115k tokens of history per question)
#   data/longmemeval/longmemeval_oracle.json      (evidence sessions only; for smoke tests)
python -m salience.bench layer1 --split dev                                   # Tier 1, no model needed
python -m salience.bench layer1 --split dev --strategies vector,recency_vector,salience_t2,salience_t2_fill
python -m salience.bench qa --split dev --limit 30 --budget 4000              # Layer 2 pilot via Ollama
python -m salience.bench layer1 --split test                                  # held-out, run once
```

- **Strategies:**
  - `recent` (FIFO window);
  - `bm25` (top-k);
  - `vector` (RAG; nomic-embed-text via Ollama);
  - `recency_vector`;
  - `salience_t1` and `salience_t2` (Tier 2 adds embeddings to relevance);
  - `full` and `oracle` (gold turns).

  The plain salience variants stop when items stop being worth their tokens. The `_fill` variants spend the whole
  budget, for an equal-budget comparison.
- **Layer 1 metrics,** at 1k/2k/4k/8k tokens:
  - turn recall;
  - all-evidence rate;
  - session recall;
  - tokens used.

  Results are broken down by question type, with paired bootstrap 95% CIs (salience minus each baseline). Output
  goes to `results/longmemeval/` as `layer1_rows.jsonl`, `layer1_summary.json` and `layer1_report.md`.
- **Layer 2 QA pilot:**
  - A local model (default `qwen2.5-1.5b-instruct`, Apache-2.0, imported into Ollama from GGUF) answers from each
    strategy's context.
  - Graded by a contains-answer proxy, plus an optional LLM judge (`--judge claude-opus-5-5`; needs `anthropic`).
  - The run can be resumed.
- **Split:** a fixed hash split (about 80% `dev` / 20% `test`) by question id. Tune on `dev` only; the `test` run is
  the pre-registered one.
- **Decay:** LongMemEval sessions span weeks, so decay uses elapsed hours (`now` = the question date), not turn count.
- **History.** On the dev split with formula 0.1.1 (379 questions), salience Tier 1 lost to BM25 at every budget
  (26 / 36 / 54 / 78% vs 73 / 80 / 84 / 88% answer-turn recall at 1k/2k/4k/8k). Formula 0.2.0 was tuned on dev
  only, then run once on the held-out split.
- **Held-out result (91 questions, formula 0.2.0), salience minus BM25, answer-turn recall:** +3.5 [−0.9, +8.1] at
  2k, +4.4 [+1.1, +8.4] at 4k, +3.6 [+0.7, +7.6] at 8k points (paired bootstrap 95% CIs).
- **Pre-registered gate not met yet:** the gate is ≥ 5 points over the best **vector-RAG** baseline at an equal
  budget. These gains are below 5 points and are against BM25; the vector baseline has not been run.
- **Known quirks:**
  - Some answer sessions have no turn labelled `has_answer`, so `oracle` session recall is under 100%.
  - Novelty ignores very common word pairs on long conversations, for speed.

## Relation to the earlier prototypes

| Prototype | What was reused here |
|---|---|
| Six-factor scoring prototype | The six-factor idea, half-life decay, per-factor "why" notes, and the Agent A vs B idea (became the quality check) |
| Salience Feed extension | Novelty from word-pair overlap against **older** items only; risk patterns (scam rules became manipulation rules); the hard rule that strong relevance must not be buried by age |

## Before a release

```
python -m unittest discover -s tests -v
python conformance/check_vectors.py
python -m build                                            # wheel + sdist (data/, results/, ui/, reports excluded)
SALIENCE_PRIVATE_WORDS="word1,word2" python scripts/release_check.py   # must print 0 findings
```

## Not built yet (gated by the plan)

- public package release (PyPI)
- hosted API and proxy
- MCP server
- signed receipts
- Tier 2 embeddings in replay (used in `bench/`; not yet wired into the replay CLI)
- Track B
