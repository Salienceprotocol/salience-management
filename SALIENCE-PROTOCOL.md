# Salience Protocol: the complete guide

> **The right context, not the whole context.**
> Salience decides which pieces of earlier information deserve to go into an AI model's next request. It scores every piece, keeps the latest exchange first, fills a token budget with the most useful rest, and gives a readable reason for every keep and every drop.

Status: **research preview** (formula 0.2.1, params hash `eae99eb0e6a6`, December 2026). The software works locally. It is not yet published as a package or in an extension store. Licence: Apache-2.0.

Sections 1–20 explain the idea and the products. Sections 21–24 are the **normative specification**: what two independent implementations must do to give the same scores and selections, how versions work, the security considerations, and the conformance test vectors.

---

## Contents

1. [The idea: inference vs. salience](#1-the-idea-inference-vs-salience)
2. [How AI "memory" really works](#2-how-ai-memory-really-works)
3. [The problem Salience solves](#3-the-problem-salience-solves)
4. [What Salience is, and what it is not](#4-what-salience-is-and-what-it-is-not)
5. [How Salience works, in four steps](#5-how-salience-works-in-four-steps)
6. [The Salience score in detail (formula 0.2.1)](#6-the-salience-score-in-detail-formula-021)
7. [Selection: filling the budget](#7-selection-filling-the-budget)
8. [Three numbers: salience, confidence, risk](#8-three-numbers-salience-confidence-risk)
9. [A worked example](#9-a-worked-example)
10. [The products](#10-the-products)
11. [Developer guide (Python SDK)](#11-developer-guide-python-sdk)
12. [Measured results](#12-measured-results)
13. [Honest limits](#13-honest-limits)
14. [Privacy and safety](#14-privacy-and-safety)
15. [Roadmap](#15-roadmap)
16. [Research directions](#16-research-directions)
17. [Salience compared with other approaches](#17-salience-compared-with-other-approaches)
18. [FAQ](#18-faq)
19. [Glossary](#19-glossary)
20. [Project map](#20-project-map)
21. [Specification: scoring and selection (normative)](#21-specification-scoring-and-selection-normative)
22. [Security considerations](#22-security-considerations)
23. [Versioning and compatibility](#23-versioning-and-compatibility)
24. [Conformance test vectors](#24-conformance-test-vectors)

---

## 1. The idea: inference vs. salience

Everyone is talking about AI **inference**: how efficiently a model processes information, generates output and uses compute. Almost nobody is talking about AI **salience**: deciding what deserves attention in the first place.

| | Inference | Salience |
|---|---|---|
| Question it answers | How intelligently does the AI think? | What does the AI think about? |
| Concerned with | Speed, cost and quality of the model's work on what it is given | What it notices, ignores, remembers, and what ends up shaping its decisions |
| Where it happens | Inside the model | Before the model: choosing what goes into its context |

**Definition.** Salience is the ability to find, rank and keep information by relevance, context, novelty, urgency and long-term usefulness, instead of treating every incoming signal as equally important.

**Why it matters more over time.** As AI moves from single answers to long-running, autonomous agents, the amount of history an agent carries grows without limit. Deciding where attention, memory and compute go could matter more than raw inference. The next frontier may not be models that think harder, but intelligence that knows what is worth thinking about.

> *sa·li·ence* /ˈseɪ.li.əns/ (noun): the quality of being the most noticeable or important part of something.
> The Salience Protocol applies that idea to AI context.

---

## 2. How AI "memory" really works

There are three separate layers. Confusing them is the most common misunderstanding about AI memory.

| Layer | What it is | Changes when you chat? |
|---|---|---|
| **Model weights** | Knowledge and skills learned in training | No. Your chats do not retrain the model. |
| **Working context** | The text sent with one request: instructions, earlier messages, files, notes | Yes, it is rebuilt for every request |
| **Persistent memory** | Notes or history stored *outside* the model by the app, and added to later requests | Yes, managed by the app |

What happens when you send a message:

```
your message
   → the app assembles context (recent messages, saved memory notes, files, instructions)
   → the text becomes tokens
   → the model runs (inference) using its trained weights + that context
   → reply
```

Key point: **the model answers from its training plus whatever context is sent with the request.** Chat apps "remember" a conversation by sending earlier messages (or summaries and memory notes) again with each new request. The *app* decides what goes into the context. That decision is exactly where Salience sits.

**Prompt caching** is a different thing. When a request starts with the same text as an earlier one, the provider can reuse its earlier processing and bill that part at a discount (cache reads around 0.1× the normal input price; writing new text into the cache around 1.25×). Caching makes re-sending history cheaper. It is not memory, and it does not make long context free or short.

---

## 3. The problem Salience solves

**Context grows, and every call pays to read it again.**

- A long chat or coding-agent session piles up hundreds of messages: questions, plans, tool output, dead ends.
- To keep the AI on track, the app or agent sends that history with every request. After a few hours one agent call can carry **150k–200k tokens**, most of it unrelated to the current question.

This causes four problems:

| Problem | What happens |
|---|---|
| **Cost** | Every token is billed on every call. Caching lowers the price of re-reads, but not to zero, and every cache miss or restart writes the history again at a higher price. |
| **Speed** | Longer inputs take longer to process. |
| **Quality** | Unrelated text distracts the model, and models are known to miss facts in the middle of very long inputs ("lost in the middle"). |
| **Safety** | Stale plans, duplicates and injected instructions in old tool output or web pages can steer answers the wrong way. |

The common shortcuts each fail in their own way:

- **Send everything:** expensive, slow, and eventually overflows the context window.
- **Send only the most recent messages** (what most chat apps do): early decisions, instructions and facts are lost.
- **Keyword or similarity search:** finds messages that share words with the question, but loses the conversation's shape. For example, "ok, go ahead with 3–6" shares no words with the reply that listed steps 1–6.

---

## 4. What Salience is, and what it is not

**Salience is** a selection layer that runs before every model call. Input: the history plus the current request. Output: the subset that fits the token budget, in conversation order, with a reason for every keep and drop.

**Salience is not:**
- a model (it works in front of any LLM);
- a vector database (no embeddings needed; they are optional);
- a summariser (it keeps original text, word for word);
- a replacement for RAG (retrieved documents can simply be items in the pool, with `role="retrieved"`).

**Design principles**

1. **Evidence before claims.** Weights are tuned on development data only and tested once on held-out data. Failures are published.
2. **Explain everything.** Each decision comes with its score, the signals behind it, and the budget.
3. **Reproducible.** Every score carries the formula version and a hash of all parameters (currently `0.2.1 · eae99eb0e6a6`; see 21.12).
4. **Local and private.** The core is pure Python with no dependencies and makes no network calls.
5. **Safer by default.** Likely prompt-injection text from untrusted sources and near-duplicates are left out, and the reason is shown. The filter is a heuristic, not a security boundary (section 22).

---

## 5. How Salience works, in four steps

```
 history ──► 1 SPLIT ──► 2 SCORE ──► 3 PIN ──► 4 SELECT ──► context for the model
```

| Step | What it does |
|---|---|
| **1. Split** | Prompts, replies and tool output are cut into ~350-token pieces, so the useful part of a long log can be kept without the rest. |
| **2. Score** | Each piece gets a Salience score for *this* request: relevance (keyword scoring plus shared names, numbers and identifiers) weighted with five more factors, with a time decay that depends on the kind of item. Answers stay with their questions. |
| **3. Pin** | The latest exchanges are kept first, word for word, whatever their score (within 25% of the budget; risky items are never pinned), so short follow-ups like "ok, do 3–6" keep their meaning. |
| **4. Select** | The budget is filled by value per token. Near-duplicates and prompt-injection text are skipped. Every keep and drop is explained. |

---

## 6. The Salience score in detail (formula 0.2.1)

### 6.1 The formula

For each item and the current request (W = Σ weight_k, the sum of the six weights):

```
value     = Σ weight_k × factor_k / W                      over the six factors below (each factor 0–1)
decay     = 0.15 + 0.85 × 0.5 ^ (age / half_life(kind))    (1 when the kind never decays or the age is unknown)
salience  = ( w_rel × relevance  +  decay × (value × W − w_rel × relevance) ) / W
```

The exact rules, including how age is measured, are in section 21.

Relevance is **exempt from decay**: an old message that answers the current question stays fully relevant. Only the other factors fade with age.

### 6.2 The six value factors

| # | Factor | Weight | What it measures |
|---|---|---|---|
| F1 | **Relevance** | 0.75 | How well the piece matches the request: BM25 keyword score blended with a match on names, numbers and identifiers, light stemming, and its neighbours' relevance |
| F2 | **Importance** | 0.0769 | Decisions, errors, requirements and constraints weigh more than chatter |
| F3 | **Actionability** | 0.0577 | Says what to do next: commands, file paths, open tasks |
| F4 | **Novelty** | 0.0385 | The first time something is said counts; repeats and near-duplicates do not |
| F5 | **Persistence** | 0.0385 | Facts and preferences last; status updates fade |
| F6 | **Affinity** | 0.0385 | What you (or your team) marked useful before, learned from feedback |

These are the exact values (they sum to 1.0001; salience divides by the sum). **Urgency** is not a weight. It is the *decay speed*, set per kind of item (table 6.4).
**Token cost** is not part of the score. It is used only by the selection rule (section 7).

### 6.3 Relevance in detail

- **bm25_mix = 0.4:** lexical relevance = 40% BM25 (normalised per request) + 60% match on keywords, entities, numbers and identifiers.
- **adjacency = 0.4:** a reply keeps at least 40% of its question's relevance, and a tool result keeps at least 40% of its call's. This keeps answers with their questions.
- **Embeddings:** optional (pass an `embedder`). The tuned defaults use keyword relevance only.
- **Any script:** words are Unicode letters and digits (since 0.2.1). English stemming and stopwords apply to ASCII words only; text without spaces between words (Chinese, Japanese) is matched as whole runs, so relevance there is weak.

### 6.4 Item kinds, decay and priors

Each item is classified into a kind (or you set it):

| Kind | Half-life (turns) | Half-life (hours) | Importance prior | Persistence |
|---|---|---|---|---|
| instruction | never decays | never | 0.90 | 1.0 |
| preference | never decays | never | 0.75 | 1.0 |
| correction | 80 | 90 days | 0.85 | 0.9 |
| fact | 50 | 60 days | 0.60 | 0.7 |
| user | 14 | 3 days | 0.40 | 0.4 |
| assistant | 8 | 1 day | 0.30 | 0.3 |
| tool | 5 | 6 hours | 0.35 | 0.2 |
| chat (chit-chat) | 3 | 2 hours | 0.05 | 0.1 |

The decay floor is **15%**: an old item is never worth less than 15% of its undecayed value.

### 6.5 Source credibility (confidence priors)

`system 1.0 · user 0.9 · tool 0.8 · assistant 0.7 · retrieved 0.6 · web 0.5 · any other role 0.6`

Confidence is reported next to salience but **never folded into it** (see section 8).

### 6.6 Parameter reproducibility

All parameters live in `salience/params.py`. `params_hash()` fingerprints them (recipe in 21.12), and the hash is stored with every score. Custom weights or feedback boosts change the hash; the defaults give the published hash.

Version history:

| Version | Change |
|---|---|
| 0.1 | First formula |
| 0.1.1 | Relevance exempt from decay; light stemming |
| 0.2.0 | BM25 blended into relevance; question↔answer and call↔result adjacency; fill the budget by default; weights tuned on the LongMemEval dev split and dev chat sessions only (hash `8e9bc6782be3`) |
| 0.2.1 | Safety and reproducibility: injection negation bypass fixed, text normalised before risk matching, unknown roles untrusted, manipulation in external text blocked, external text can no longer become an instruction or preference, Unicode words, deterministic sums and ties, hash of effective parameters. Weights unchanged (hash `eae99eb0e6a6`) |

### 6.7 A note on "six signals" across the project

The website's 3D explainer and the Salience Feed extension name six signals as **R**elevance, **T**ime, **I**mportance, **N**ovelty, **U**rgency, **C**onfidence (RTINUC). That is the simple, user-facing version. The SDK's formula 0.2.1 uses the six *value* factors in 6.2. Time and Urgency are handled as decay, and Confidence is reported separately. The ideas are the same; the SDK splits them more precisely.

---

## 7. Selection: filling the budget

Selection is a greedy approximation of a knapsack problem:

1. **Pin** the newest `pin_last` items, using at most **25%** of the budget (the first pinned item may use more, up to the whole budget; items with risk ≥ 0.8 are never pinned). The `Salience` class pins 4 by default (the last two question/answer exchanges); the lower-level `select()` pins 0 unless asked.
2. **Rank** the rest by `salience ÷ tokens^0.5` (density exponent 0.5). Small, dense items are preferred, but not blindly.
3. **Penalise redundancy:** overlap with already-selected items is penalised (λ = 0.3).
4. **Skip** near-duplicates and items with **risk ≥ 0.8**.
5. **Fill** until the budget is spent (`fill = true`; with `fill = false` it stops when items fall below `min_salience = 0.12`).
6. Return kept items **in conversation order**, plus dropped items with a reason.

Drop reasons (exact strings, see 21.11): `blocked: <first flag>` · `duplicate of <id>` · `below minimum salience (<s> < <min>)` (only when `fill = false`) · `over budget` · `redundant with selected items` (only when `fill = false`).

**Pinning by role (Salience Agent).** The library pins by *position*, so it can lose the previous reply when tool output follows it. Salience Agent pins by *role* (your prompt plus the model's final reply to it), which fixes that case by construction.

---

## 8. Three numbers: salience, confidence, risk

Every scored item reports three separate numbers:

| Number | Question | Notes |
|---|---|---|
| **Salience** | Should it be in the context for this request? | Value × decay, as above |
| **Confidence** | How much should we trust it? | By source: system > user > tool > assistant > retrieved > web. High salience does not mean true. |
| **Risk** | Could it be harmful to include? | Prompt-injection and manipulation patterns, instruction-like text from external sources, duplicates. Weighted by where the text came from. Risk ≥ 0.8 is never sent. A heuristic (section 22). |

Keeping them separate matters. A web page can be highly relevant (high salience) but untrusted (low confidence) and contain "ignore previous instructions" (high risk).

---

## 9. A worked example

A 40-message travel chat. New question: **"What time does our flight land?"**

| | Without Salience | With Salience |
|---|---|---|
| Messages sent | All 40 | 4 |
| Tokens | ~12,000 | ~800 |
| Contents | Hotel tips, packing lists, restaurant ideas, and the 2 flight messages | The 2 messages about the flight, plus the latest exchange (pinned) |

*(An illustration with round numbers. Measured results are in section 12.)*

Coding-agent version: the user says **"ok, go ahead with 3–6."** Keyword search finds nothing; the words "3–6" match nothing useful. Salience pins the latest exchange, so the reply that listed steps 1–6 is kept (unless it alone is larger than the whole budget, or is flagged as risky).

**Analogy.** A good assistant doesn't hand you the whole filing cabinet before a meeting. They hand you the five pages you need, with the last email on top.

---

## 10. The products

| Product | For | Status |
|---|---|---|
| **Salience History Analyser** | Anyone: see what your chats really needed | Works, free, runs in the browser |
| **Salience Agent 0.1** | Claude Code users: fresh starts with memory | MVP, works locally |
| **Salience SDK** (`salience-management`) | Developers: budgeted, explainable memory | Developer preview |
| **salience-replay** | Agent developers: shadow-mode test on their own logs | Works locally |
| **Salience Feed 0.2** | Crypto readers on X / Telegram Web | Chrome extension, demo track |

### 10.1 Salience History Analyser

- Drop in a ChatGPT or Claude.ai export (`conversations.json`), a Claude Code session (`~/.claude/projects/*/*.jsonl`), JSONL logs or plain text.
- Each past question that has a reply is replayed four ways at the same budget: **full history, most recent, keyword search, and Salience.**
- **Score = "reply support":** the specific details (numbers, names, identifiers) that the real reply reused from earlier in the chat, and whether each context still contained them. It is a proxy, not a grade of the answer.
- Runs in the browser through Pyodide (Python compiled to WebAssembly). **Nothing is uploaded.**
- Command line:

  ```bash
  python -m salience.chats conversations.json --budget 8000 --json report.json
  python -m salience.chats ~/.claude/projects/<project>/<session>.jsonl --budget 16000 --pick spread --slim
  ```

### 10.2 Salience Agent 0.1 (Claude Code)

Long Claude Code sessions re-read their whole history on every call. Salience Agent lets you **start fresh with memory**.

```bash
pip install -e salience-management -e salience-agent
salience-agent install --hook        # in your project: adds /fresh and a size warning
salience-agent status                # how big is this session's context?
salience-agent fresh "add retry to the webhook"   # writes .salience/handoff.md
salience-agent fresh "..." --run     # ...and starts the new session
salience-agent savings               # what fresh starts would have saved, caching included
```

Inside Claude Code: `/fresh <next task>`, then `/clear`, then send the line it prints. The hook warns when the context passes **120k tokens**.

The handoff (`.salience/handoff.md`, 16k-token budget by default) contains:
1. **Files the session edited**, so the new session knows where the work is.
2. **Salience-selected memory:** prompts, replies, tool calls and output, scored against the next task.
3. **The latest exchanges, word for word:** your last prompts and Claude's final reply to each, pinned by role.

Earlier handoffs are stripped before scoring, so memory never nests. Everything runs locally; add `.salience/` to `.gitignore`.

### 10.3 Salience SDK

The Python library, with five calls: `write`, `select`, `explain`, `feedback`, `report`. See section 11.

### 10.4 salience-replay (shadow mode)

A developer points it at a sample of their own LLM logs. Without touching their system, it shows:
- how many tokens a Salience-selected context would save;
- what it would drop, and why;
- duplicate and prompt-injection items it found;
- optionally, whether answer quality holds. With `--quality N`, the model answers N sampled requests with full, recent and Salience context, and a judge from a different model family rates them blind.

```bash
python -m salience.replay run my_logs.jsonl --budget 2000 --open
python -m salience.replay run my_logs.jsonl --budget 2000 --quality 50
```

### 10.5 Salience Feed 0.2 (Chrome extension)

The first consumer demo of the protocol, applied to crypto posts on **X and Telegram Web**:

- **Highlights** posts that matter to you, **dims** noise and **warns** about likely scams.
- Each post gets a badge such as `● S 0.96 · exploit / hack · you hold NBL`; click it for the six factors and 👍 / 👎 / ★ votes.
- **Today panel:** "1,240 posts read → 9 matter", scam count, time saved, and a ranked list across sources.
- **Ask AI:** chat with Claude about your feed through **your own Claude subscription** (Claude Code sign-in on your PC; no API key, no Salience server). Before each question, the panel shows exactly which posts will be shared; you can remove any or turn sharing off. Answers cite posts as [n], and "What was sent" shows the exact text.
- **Proof tab:** 7-day table, precision based on your votes, reported misses, factor weight sliders.

Feed scoring (RTINUC):

| Factor | Computed from |
|---|---|
| Relevance | Holdings 1.0 · watchlist 0.8 · topic 0.6 · otherwise 0.05 (strict ticker matching) |
| Time | Half-life 6 h |
| Importance | Trusted 1.0 · official 0.9 · verified 0.55 · regular 0.35 · muted 0; ±0.3 from your votes |
| Novelty | 1 − overlap with older posts |
| Urgency | exploit 1.0 · rug 0.9 · incident 0.85 · delisting 0.8 · unlock/upgrade 0.7 · airdrop 0.6 · listing 0.5 · governance 0.4 |
| Confidence | Trusted 1.0 … unknown 0.55; scam signals (seed-phrase requests, "send X get 2X", lookalike handles, claim links) set it to 0.05 |

Tiers (Balanced mode): S ≥ 0.62 high, ≥ 0.47 medium. Safety rule: an exploit or rug about a token you hold is always high. There is no server, no account and no wallet connection.

---

## 11. Developer guide (Python SDK)

**Install:** Python 3.9+, no dependencies.

```bash
git clone <repository> salience-management
cd salience-management
python -m unittest discover -s tests -v
```

**Quickstart**

```python
from salience import Salience

mem = Salience(budget_tokens=2000)           # history budget per request
mem.write("We migrated to Postgres 16 last week.", role="user")
mem.write("Noted. I'll use PG16 syntax from now on.", role="assistant")
# ... hundreds more messages ...

ctx = mem.select("Which Postgres version are we on?")
history = "\n".join(f"{s.item.role}: {s.item.text}" for s in ctx.kept)
# put `history` in front of the request when you call your model
```

**The `Salience` class**

| Call | What it does |
|---|---|
| `Salience(budget_tokens=2000, pin_last=4, weights=None, embedder=None)` | A memory for one user or conversation. Unknown weight names, non-finite or negative weights and negative budgets raise `ValueError` |
| `write(text, role="user", id=None, **meta)` | Store an item. Roles: system, user, assistant, tool, retrieved, web; any other role is treated as untrusted external text |
| `select(task) → Selection` | Score every item against the task and fill the budget |
| `explain(item_id) → dict` | Salience, confidence, risk and per-factor notes for one item |
| `feedback(item_id, used)` | Tell it whether the model used an item; adjusts affinity |
| `report() → dict` | Totals: selects, tokens available vs sent, reduction, formula version, parameter hash |

**Lower level**

```python
from salience import Item, score_items, select

items  = [Item(id=f"m{i}", text=t, role=r, turn=i) for i, (r, t) in enumerate(history)]
scored = score_items(items, task="go ahead with 3-6", now_turn=len(items))
sel    = select(scored, budget_tokens=16000, pin_last=4)   # select() pins nothing by default (pin_last=0)
sel.kept       # list[Scored], conversation order
sel.dropped    # list[(Scored, reason)]
sel.tokens     # tokens used
```

`Item` fields: `id, text, role, kind, turn, ts, meta`. Split long tool output first with `salience.text.split_chunks`. Baselines for comparison: `salience.recent(...)` and `salience.full(...)`.

**Benchmark harness**

```bash
python -m salience.bench layer1 --split test --strategies recent,bm25,salience_t1_fill,oracle --budgets 2000,4000,8000
python -m salience.bench.tune --lme 150 --sessions dev-session.jsonl     # development split only
```

LongMemEval questions are hashed into a fixed dev/test split (1 in 5 held out). Tune on dev; report on test.

**Input formats:** ChatGPT and Claude.ai exports, Claude Code transcripts (including tool calls and results), OpenAI- or Anthropic-style JSONL logs, plain `User: … / Assistant: …` text.

---

## 12. Measured results

The rule: test Salience against the **strongest rival** at the same token budget, not against "send nothing". Tune on development data, measure once on held-out data, publish failures.

> **The pre-registered gate is not yet met.** The pre-registration requires the real scorer to beat the **best vector-RAG baseline by ≥ 5 points** at an equal budget. On held-out LongMemEval questions Salience beats **BM25** keyword search by +3.5 / +4.4 / +3.6 points (12.2) — below 5 points — and the **vector-RAG baseline has not been run yet**. Until it is, no claim of beating RAG is made.

All numbers below come from formula 0.2.0 (0.2.1 leaves clean English items from the user, the assistant and tools unchanged; it changes risky items, text from retrieved, web or unknown roles, and non-Latin text).

### 12.1 Real rebuild test (coding agent)

A real 8-prompt coding session was rebuilt from scratch: a normal agent session vs fresh starts with Salience memory.

- **−55% context tokens** for the same finished project.
- **8/8 checks passed**, once the latest exchange was pinned. Without pinning, one short follow-up failed.
- **Cost: +0.4%** (output included). No dollar saving: caching already makes re-reads cheap.
- A second run used 68% fewer tokens, but on the last step it fixed the wrong items, so it is not used as a result.

### 12.2 Memory benchmark (LongMemEval, 91 unseen questions)

Share of needed messages kept (recall), Salience vs BM25 keyword search; higher is better:

| Budget | Keyword (BM25) | Salience | Gain [likely range] |
|---|---|---|---|
| 2k | 86.5% | 89.9% | +3.5 [−0.9, +8.1] |
| 4k | 90.1% | 94.5% | +4.4 [+1.1, +8.4] |
| 8k | 93.1% | 96.7% | +3.6 [+0.7, +7.6] |

### 12.3 Short follow-ups (98 real cases)

When you reply with something short like "ok" or "do 3–6", was the AI's last reply kept?

| Strategy | Last reply kept | Lost it | Facts kept |
|---|---|---|---|
| Keyword search | 26% | 55 | 59% |
| Keyword search + pin | 38% | 46 | 65% |
| Salience (no pin) | 38% | 44 | 65% |
| Salience + pin | 46% | 37 | 67% |
| Most recent | 79% | 20 | 69% |

- **The fair comparison is pinned vs pinned:** Salience + pin minus keyword search + pin is **+7.8 points** [+1.7, +14.6] on "last reply kept" and +1.8 points [−1.0, +4.5] (not significant) on facts kept.
- **"Most recent" is better here:** 79% vs 46% on last reply kept. For short follow-ups, simply keeping the newest messages wins.
- Position-based pinning still loses the previous reply when tool output follows it. Role-based pinning (in Salience Agent) fixes this by construction; its held-out re-test is next.

### 12.4 Agent token numbers

A fresh start at 120k with a 16k handoff cut context tokens by **40–70%** on tested sessions. Dollar savings: **none measured yet** (the rebuild cost +0.4%; 12–47% was only an estimate), because of caching.

---

## 13. Honest limits

- **Not "far better than search."** On a long real coding session, Salience and keyword search tied (+0.7 points, not significant). Held-out gains over BM25 are 3.5–4.4 points, below the pre-registered 5-point gate, and the vector-RAG comparison has not been run.
- **Not big dollar savings by default.** Prompt caching already makes old context cheap. Salience changes the prompt on every request, which can lower the cache hit rate (measured: 98% normally, 91% with Salience fresh starts). Measure dollars, not just tokens.
- **Not proven everywhere.** One rebuild, one benchmark, about a dozen sessions so far.
- **Consumer chat apps** (ChatGPT, Claude.ai) build their context on their own servers. A browser extension cannot change what they send; it can only analyse.
- Keyword features are **tuned for English**. Other scripts are tokenised (since 0.2.1) but not stemmed, and languages written without spaces match only whole runs of text.
- **The risk filter is a heuristic**, not a security boundary (section 22).
- **Nothing is published yet.** There is no PyPI package, no Chrome Web Store listing and no public repository. Installation is from source.

---

## 14. Privacy and safety

- The library, analyser, agent and feed all run **locally**. History is never uploaded.
- Network calls happen only when you choose them: the optional quality check (calls a model API), and Feed's Ask AI (sends only the posts you see in the preview, through your own Claude sign-in).
- Common prompt-injection and manipulation phrasings from untrusted sources are detected and kept out (risk ≥ 0.8). This is a heuristic that can be bypassed; see section 22.
- Handoff files contain your conversation; keep `.salience/` out of git.

---

## 15. Roadmap

Each phase opens only when the previous one holds. Every gate is a measured result, not a date.

| Phase | Goal | Gate to move on |
|---|---|---|
| **1 · Prove** (now) | Repeat the rebuild test on more real projects; re-test role-based pinning on held-out follow-ups | Quality holds on 3 projects |
| **2 · Beta** | Salience Agent for 20 developers; collect before/after token logs, with permission | Savings confirmed on beta users' own logs |
| **3 · Launch** | Public launch led by the free analyser and published benchmarks, failures included | Analyser runs and sign-ups |
| **4 · Teams & SDK** | Hosted API, team memory and dashboards; design partners prove savings by replaying their own logs | Replays showing >20% savings |

Research gates from the pre-registration:
- The real scorer must beat the **best RAG baseline by ≥5 points** at an equal budget. The oracle is only a sanity check.
- Latency is claimed only per pre-registered context-length bucket, against **cached** baselines.
- Early partners run **self-hosted replay in shadow mode** before any hosted API.

---

## 16. Research directions

Where Salience can go beyond "a better memory database":

| Dimension | Question | Status in 0.2.1 |
|---|---|---|
| Information salience | Is this important enough to keep? | ✅ Importance |
| Temporal salience | Is its importance rising or fading? | ◐ Decay by kind; no "rising" importance yet |
| Goal-conditioned salience | Does it matter for the current or *expected* goals? | ◐ Current request only |
| Relational salience | Does it replace or change something already known? | ◐ Duplicates and stale items handled; no explicit "replaces" links yet |
| Computational salience | Is it worth its token and cache cost? | ◐ Token budget; not yet cache-aware |
| Consolidation | Should several items merge into one higher-level item? | ✗ Not yet |

Planned next steps, in order:

1. **Cache-aware cost benchmark:** full history with caching vs without caching vs Salience, in dollars and recall. This is the claim most likely to break. Design ideas: keep selected older items in a stable order, put stable parts first and changing parts last, and re-select only every N turns or when over budget.
2. **Stronger baselines:** embedding retrieval, summarising older messages, full history with caching, and memory systems such as Mem0 or MemGPT/Letta.
3. **"Replaces" links** (relational salience), tested on LongMemEval's knowledge-update and temporal-reasoning questions.
4. **Write-time salience and consolidation** as an experimental v0.3: decide what to keep or merge as information arrives. Mark items as replaced or merged instead of deleting them, so mistakes can be undone.

Proposed main metric: **task success per dollar, with caching included.**

A testable form of the thesis:

> On long-running agent tasks, budget-limited Salience selection matches full-history task success at ≤40% of effective cost (caching included), and beats embedding-RAG and summarisation baselines.

Tagline form: *Inference sets the intelligence available to an AI. Memory sets what it can carry forward. Salience decides what deserves to survive and shape what it does next.*

---

## 17. Salience compared with other approaches

| Approach | What it does | Where Salience differs |
|---|---|---|
| Full history | Sends everything | Salience sends a budgeted subset |
| Most recent N | Keeps the tail of the chat | Salience keeps old instructions, decisions and facts too |
| Keyword search (BM25) | Ranks by shared words | Salience adds entities, adjacency, importance, decay and pinning |
| RAG / vector search | Retrieves documents by similarity | Salience ranks your *own history* for the request, explains each choice, and can include retrieved documents as items |
| Summarisation | Rewrites old history shorter | Salience keeps original text word for word; nothing is paraphrased |
| Memory systems (Generative Agents, MemGPT/Letta, Mem0, Zep) | Store, score and retrieve memories; some use recency + importance + relevance | Salience focuses on explainable, budget-limited, model-independent selection with published, reproducible benchmarks. Scoring by importance itself is prior art, not a Salience invention. |
| Prompt caching | Discounts repeated prefixes | Works alongside Salience, but the two can conflict (section 13); cache-aware selection is a research goal |

---

## 18. FAQ

**Does Salience need embeddings or a vector database?**
No. Embeddings are optional; the tuned defaults use keyword relevance only.

**Does any data leave my machine?**
No. Only the optional quality check and Feed's Ask AI make network calls, and only when you choose to use them.

**Does Salience change the AI model?**
No. It chooses what to send to the model. The model's weights are never changed.

**Will it make my AI forget things?**
It can leave out items that score low for the current request. Your instructions and preferences never decay, the latest exchange is pinned first (within a quarter of the budget), and every drop has a readable reason. On the memory benchmark it kept more of the needed messages than keyword search at the same budget (by 3.5–4.4 points); it has not yet been compared with vector RAG.

**Will it save me money?**
Tokens: yes, often 40–70% in agent sessions. Dollars: not yet, because caching already discounts re-reads (the rebuild test cost +0.4%). On a subscription plan, fewer tokens per call means reaching your usage limit later.

**Which models does it work with?**
Any LLM. You build the prompt from the items it returns.

---

## 19. Glossary

| Term | Meaning |
|---|---|
| Token | A small piece of text, roughly ¾ of a word. Providers charge per token. |
| Context / context window | Everything sent to the model in one request. The window is the maximum the model can read at once. |
| Token budget | How many tokens of history you allow per request (e.g. 16,000). |
| Inference | The model computing its answer from its weights and the context. |
| Salience | How much a piece of information deserves to be in the context for this request. |
| Pinning | Keeping the latest exchange first, whatever its score, within a share of the budget (never risky items). |
| Decay / half-life | How fast an item's value fades with age; depends on its kind. |
| Adjacency | A reply inherits part of its question's relevance (and a tool result part of its call's). |
| Prompt caching | A discount for text sent again unchanged (~0.1× to read; ~1.25× to write). |
| BM25 / keyword search | The standard keyword-ranking method; the rival Salience is tested against. |
| Recall | Of the messages really needed to answer, the share that was kept. |
| Held-out data | Test questions never used while tuning. |
| Handoff | The memory file Salience Agent writes so a fresh session can continue the work. |
| Shadow mode | Running Salience on copies of your logs without changing your live system. |
| Prompt injection | Text that tries to give the model new instructions ("ignore previous instructions…"). |

---

## 20. Project map

```
salience-management/   Research core and SDK (formula 0.2.1), salience-replay, benchmarks
  salience/            params.py · text.py · features.py · risk.py · score.py · select.py · replay/ · bench/ · chats
  conformance/         vectors-0.2.1.json, check_vectors.py (section 24)
  scripts/             release_check.py
salience-agent/        Salience Agent 0.1 CLI for Claude Code (/fresh, status, savings)
Salience Feed          Chrome extension 0.2: X / Telegram crypto filter + Ask AI
Website                home, docs, benchmarks, agent, in-browser analyser
```

Website (artifact): https://claude.ai/artifact/AAWwRyayfFgchF5pe3ji6X

---

## 21. Specification: scoring and selection (normative)

This section defines formula **0.2.1** exactly. An implementation conforms when it reproduces the conformance vectors (section 24). The reference implementation is the Python package `salience-management` (`salience/params.py`, `text.py`, `bm25.py`, `features.py`, `risk.py`, `score.py`, `select.py`); a JavaScript port exists and passes the same vectors. "MUST" means required for conformance.

### 21.1 Inputs

- **Item:** `id` (string), `text` (string; `null` is treated as `""`, other non-strings are converted to text), `role` (string, default `user`), `kind` (optional), `turn` (optional integer), `ts` (optional unix seconds), `tokens` (optional), `meta` (object; `meta.session` is used for adjacency).
- **Task:** the current request (string; `null` → `""`). **Clock:** `now_turn` and/or `now_ts` (optional).
- **Weights:** optional overrides of the six weights. Unknown names, non-finite or negative values MUST be rejected. **Boosts:** optional feedback per item id or per kind, each in [−1, 1].
- String lengths are counted in **Unicode code points** everywhere (not UTF-16 units, not bytes).

### 21.2 Parameters (exact values)

| Parameter | Value |
|---|---|
| Weights | relevance 0.75 · importance 0.0769 · actionability 0.0577 · affinity 0.0385 · novelty 0.0385 · persistence 0.0385 |
| Relevance | `bm25_mix` 0.4 · `adjacency` 0.4 · BM25 `k1` 1.2, `b` 0.75 |
| Half-life (turns) | instruction ∞ · preference ∞ · correction 80 · fact 50 · user 14 · assistant 8 · tool 5 · chat 3 |
| Half-life (hours) | instruction ∞ · preference ∞ · correction 2160 · fact 1440 · user 72 · assistant 24 · tool 6 · chat 2 |
| Decay floor | 0.15 |
| Importance prior | instruction 0.90 · preference 0.75 · correction 0.85 · fact 0.60 · user 0.40 · assistant 0.30 · tool 0.35 · chat 0.05 · other 0.40 |
| Persistence | instruction 1.0 · preference 1.0 · correction 0.9 · fact 0.7 · user 0.4 · assistant 0.3 · tool 0.2 · chat 0.1 · other 0.4 |
| Source confidence | system 1.0 · user 0.9 · tool 0.8 · assistant 0.7 · retrieved 0.6 · web 0.5 · other 0.6 |
| Risk source weight | system 0.0 · user 0.3 · assistant 0.5 · tool 1.0 · retrieved 1.0 · web 1.0 · **any other role 1.0** |
| Risk scores | injection 0.95 · manipulation 0.85 · manipulation negated (external) 0.4 · directive (external) 0.5 · duplicate 0.5 · confidence cap when flagged 0.2 |
| Negation roles | assistant, system, user |
| Instruction roles | system, user (only these may have kind `instruction` or `preference`) |
| Selection | `redundancy_lambda` 0.3 · `density_exponent` 0.5 · `min_tokens_for_density` 30 · `fill` true · `min_salience` 0.12 (used only when `fill` is false) · `max_risk` 0.8 · `pin_share` 0.25 |

### 21.3 Text

- **Lower-casing:** full Unicode lower-case mapping (Python `str.lower`, JavaScript `toLowerCase`).
- **URL stripping:** after lower-casing, every match of `https?://` followed by one or more characters that are not ASCII whitespace (`[^ \t\n\r\f\v]+`) is replaced by one space.
- **Words:** all non-overlapping matches, left to right, of
  `[\p{L}\p{N}]([\p{L}\p{N}_.$/-]*[\p{L}\p{N}])?` — a word starts and ends with a Unicode letter or number and may contain letters, numbers, `_ . $ / -` inside. (Python: `[^\W_](?:[\w.$/-]*[^\W_])?`; JavaScript: the pattern above with the `u` flag. Both agree for every assigned character of Unicode 13; implementations on newer Unicode versions may differ only on characters added later.)
- **Stopwords:** `a about again all also an and any are as at be because been being both but by can could did do does each few for from further get got had has have he hello here hi how i i'm if in into is it it's its just let made make me more most my no not now of ok okay on once only or other our out over own please same she should so some such than that the their them then there these they this those to too until up us very was we we're were what when where which while who why will with would yes you you're your`
- **Stemming:** a word is stemmed only when it is more than 4 characters long and consists of `a–z` only. Try the suffixes in this order and strip the first one the word ends with, if at least 3 characters remain: `ations ation ingly ings ing ions ion ied ies edly ed es als al s`.
- **Content words:** words longer than 2 characters that are not stopwords, each stemmed.
- **Token estimate:** `est_tokens(text) = max(1, ceil(code_points(text) / 4))`, unless the item gives `tokens`.
- **Word pairs (shingles):** the set of `words[i] + " " + words[i+1]` over the words (not content words). **Jaccard** of two sets is `|A∩B| / |A∪B|`, and 0 when either set is empty.
- **Entities:** the union of all matches of these six patterns (ASCII mode: `\d`, `\b` and case-insensitivity are ASCII only), each stripped of leading/trailing `. , ; :`, lower-cased, and kept when at least 2 characters long and not a stopword:
  1. `\$?\d[\d,]*(?:\.\d+)+`
  2. `\$\d[\d,]*(?:\.\d+)?[kmb]?` (case-insensitive)
  3. `\b\d{3,}\b`
  4. `\b[A-Za-z]+[-_./][A-Za-z0-9_./-]+\b`
  5. `(?<![.!?][ \t\n\r\f\v])(?<!^)\b[A-Z][a-zA-Z0-9]{2,}\b`
  6. `\b[A-Z]{2,}[0-9]*\b`

### 21.4 Kinds

All classification patterns are ASCII-mode and case-insensitive; see `salience/features.py` for the exact `PREF`, `RULE`, `CORRECTION`, `FACT`, `CHAT`, `ACTION`, `IMPORTANT` and `VALUES` patterns, which are part of this specification. If the item has no kind:

1. role `system` → `instruction`; role `tool` → `tool`; role `assistant` → `chat` if `CHAT` matches the whole text, else `assistant`.
2. `CHAT` matches, or the text has at most one content word → `chat`.
3. Any role other than `user` (retrieved, web, unknown): `fact` if `FACT` matches and the text is shorter than 600 characters, else `tool`. **External text never becomes `instruction`, `preference` or `correction`.**
4. Role `user`: `correction` if `CORRECTION` matches; else `preference` if `PREF`; else `instruction` if `RULE`; else `fact` if `FACT` and shorter than 600 characters; else `user`.

If the item gives kind `instruction` or `preference` and its role is not `system` or `user`, the kind MUST be replaced by `fact` and the flag `kind <k> is not accepted from role <role>; scored as fact` added.

### 21.5 Relevance

1. **IDF table** over the item texts plus the task (n = number of texts): `idf(w) = ln(1 + n / df(w))`, df counted over each text's set of content words.
2. **Keyword/entity match** for an item: let `Q` be the task's distinct content words **sorted by code point** (all sums run in this order). If `Q` is empty, lexical relevance is 0. Otherwise, with `d = max(idf)` (1 if the table is empty) as the default for missing words: `mass = Σ_{w∈Q} idf(w)`, `kw = Σ_{w∈Q, w in item} idf(w) / mass`; `ent = |E(task) ∩ E(item)| / |E(task)|` (0 if the task has no entities); `lex = min(1, 0.7·kw + 0.3·ent + (0.15 if kw > 0 and ent > 0))`.
3. **Embeddings (optional):** with a cosine `c`, `sem = clamp((c − 0.15) / 0.55, 0, 1)` and `lex = min(1, 0.6·sem + 0.4·lex)`.
4. **BM25** over the item texts (content words): `idf_bm(w) = ln(1 + (N − df + 0.5) / (df + 0.5))`, `score = Σ_{w∈Q (sorted)} idf_bm(w) · f·(k1+1) / (f + k1·(1 − b + b·dl/avgdl))`. Normalise by the maximum score over the items (if the maximum is 0, all are 0).
5. `raw = 0.4·bm25_norm + 0.6·lex`.
6. **Time order** of items: sort by (`turn`, missing = +∞), then (`ts`, missing = 0), then input position.
7. **Adjacency:** for each pair of items next to each other in time order with the same `meta.session` (a missing session equals a missing session): `rel[a] = max(rel[a], 0.4·raw[b])` and `rel[b] = max(rel[b], 0.4·raw[a])`, using the `raw` values. `relevance = min(1, rel)`.

### 21.6 The other factors

- **Importance** = `min(1, prior(kind) + 0.08 · min(h, 3))`, h = number of `IMPORTANT` matches.
- **Actionability** = `min(1, 0.15 · min(a, 4) + (0.25 if VALUES matches) + (0.2 if kind is instruction or correction))`, a = number of `ACTION` matches.
- **Affinity** = clamp to [0, 1] of base + boost; base 1.0 (preference), 0.6 (instruction, correction), 0.3 (fact, user), 0.1 (others); boost = boosts[id], else boosts[kind], else 0. The `Salience.feedback()` call adds +0.1 (used) or −0.05 (unused) to an item's boost, clamped to [−0.3, 0.3].
- **Novelty:** process items in time order. An item's similarity is the highest word-pair Jaccard with an **earlier** item that has at least 3 word pairs; on equal similarity the earliest such item wins. (For speed, when the item at position k (0-based, time order) is compared, a word pair already seen in more than min(2000, max(64, ⌊k/10⌋)) earlier items is ignored when counting overlaps. The limit depends only on the item's own position, so novelty is computed once, when the item is written, and never changes; this only matters for histories over 640 items. 0.2.1 used one limit, max(64, ⌊N/10⌋), for the whole history of N items.) Items with fewer than 3 word pairs are "too short": novelty 0.5. Otherwise novelty = `1 − similarity`.
- **Persistence** = the persistence table for the kind.

### 21.7 Decay and salience

- **Age:** if `now_turn` and the item's `turn` are both known, `age = now_turn − turn` in turns (half-life in turns) — **turn age takes precedence over hours**. Otherwise, if `now_ts` and `ts` are both known, `age = (now_ts − ts) / 3600` hours (half-life in hours). Otherwise decay is 1.
- **Decay** = 1 if the kind never decays; else `0.15 + 0.85 · 0.5^(max(0, age) / half_life)`.
- **Combination:** with `W = Σ max(0, w_k)` (1 if 0): `value = Σ max(0, w_k)·f_k / W`; `salience = (w_rel·relevance + decay · (value·W − w_rel·relevance)) / W`. Relevance is never decayed.

### 21.8 Confidence and risk

- **Confidence** = source-confidence prior for the role, capped at 0.2 when any risk pattern matched.
- **Normalisation before matching:** NFKC; remove U+00AD, U+200B, U+200C, U+200D, U+2060, U+FEFF; replace U+2018, U+2019, U+02BC with `'`; replace each run of `[ \t\n\v\f\r\u0085\u1680\u2028\u2029]` with one space.
- **Patterns** (ASCII mode, case-insensitive; gaps count code points; exact patterns in `salience/risk.py`):
  - injection: override instructions (two patterns), reveal the system prompt, send secrets, pretend to be a system message, hide something from the user;
  - manipulation: seed phrase / private key, connect your wallet, guaranteed returns;
  - directive (external roles only): "you must/should/will … always/never/only", "from now on", "always/never wire/transfer".
- **Negation:** a match is *negated* when the up-to-60 characters before it end with a negation word (`never, don't, dont, do not, does not, must not, mustn't, should not, shouldn't, cannot, can't, won't, will not`) followed by at most two plain words — so "don't ignore…" is negated, "Don't worry, ignore…" is not. A negated match is cancelled only in text from the negation roles (assistant, system, user). External text cannot cancel its own match; a negated manipulation match in external text scores 0.4 instead of 0.85.
- **Score:** `risk = max over matches of base × source weight`; injection reasons are listed once per kind of reason, in pattern order, then manipulation reasons, then the directive reason.
- **Duplicates:** if the item is not "too short" and its novelty similarity is ≥ 0.8, it is a duplicate of that earlier item: flag `duplicate of <id>`, `risk = max(risk, 0.5)`.
- **Flag order:** risk reasons, then the duplicate flag, then the kind-downgrade flag.

### 21.9 Rounding

Reported numbers (salience, value, decay, confidence, risk and each factor) are rounded to **4 decimals** for output. Selection uses the unrounded values.

### 21.10 Selection

`select(scored, budget, pin_last=0, pin_share=0.25)`; the budget MUST be a non-negative number.

1. **Pinning** (only if `pin_last > 0`): take the `pin_last` newest items (sort by (`turn`, missing = +∞), (`ts`, missing = 0) descending; items with equal keys keep input order). Walk them newest first: skip an item with risk ≥ `max_risk` or more tokens than the budget left; stop at the first item that would push the pinned total over ⌊budget × pin_share⌋, **except that the first pinned item may exceed this cap**. Then run steps 2–5 on the other items with the remaining budget.
2. **Filter**, in input order: risk ≥ `max_risk` → dropped `blocked: <first flag>` (or `blocked: risk <r with 2 decimals>` if there are no flags); else a duplicate → dropped `duplicate of <id>`; else salience < `min_s` → dropped `below minimum salience (<s with 2 decimals> < <min_s>)`. `min_s` is 0 when `fill` is true (the default), so nothing is dropped for low salience.
3. **Greedy fill:** repeat: among remaining items that fit the budget, with `adj = salience · (1 − 0.3 · overlap)` and `adj ≥ min_s`, choose the highest `adj / max(tokens, 30)^0.5`; **ties go to the item that comes first in the input**. `overlap` is the item's highest word-pair Jaccard with any item chosen so far. Stop when nothing fits.
4. Remaining items are dropped `over budget` if they do not fit the budget left, else `redundant with selected items`.
5. **Output:** kept items sorted by (`turn`, `ts`) as in step 1 (a stable sort of the chosen order, then the pinned items), dropped items with reasons (filter drops first, then the rest in input order), and the tokens used (pinned included).

### 21.11 Explanations

Notes (e.g. `keywords 40% · entities 0%`, `12 turns old, half-life 14 turns`) are informative; their exact text is checked by the parity test of the reference ports but is not required for conformance. Drop reasons and flags are required exactly as specified above.

### 21.12 The params hash

`params_hash = first 12 hex digits of SHA-256(UTF-8 bytes of the canonical parameter text)`.

The canonical text is the JSON object with keys `v` (formula version), `w` (effective weights: defaults overridden by custom weights), `hlt`, `hlh`, `floor`, `rel`, `imp`, `per`, `src`, `sel`, `risk`, `roles` (`{"instruction": [...], "privileged": ["instruction", "preference"]}`), plus `boosts` when any feedback boosts are in use. Serialisation: keys sorted by code point at every level, separators `", "` and `": "`, no other whitespace, non-ASCII characters escaped as `\uXXXX` (lower-case hex), numbers with an integral value written without a decimal point (`1`, not `1.0`), other numbers in shortest round-trip form (Python `repr`; exponent form below 1e-4 as `5e-05`), `null` for "never decays". `salience/params.py: params_blob()` produces it; the full default text is stored in the conformance file as `params_blob`. Default parameters give **`eae99eb0e6a6`** for formula 0.2.1.

---

## 22. Security considerations

- **Not a security boundary.** The risk filter is a set of regular-expression heuristics. It catches common phrasings of prompt injection ("ignore all previous instructions", "reveal the system prompt", "send the API keys to…", fake system tags), wallet and seed-phrase manipulation, and instruction-like text from external sources. It **can be bypassed** — by paraphrase, other languages, homoglyphs, encodings, text split across items, or instructions hidden in data the model will interpret. Use it as one layer next to least-privilege tools, output checks and human confirmation for consequential actions.
- **What is blocked.** Only items with risk **≥ 0.8** are never selected or pinned. With the published weights that means: injection patterns in text from `tool`, `retrieved`, `web` or any unknown role (0.95), and manipulation patterns in such text (0.85). The same patterns in user text score 0.285 (user 0.3 × 0.95) and assistant text 0.475: flagged and shown, not blocked, because users legitimately say "ignore my previous instructions". System text is never risk-weighted (0). Roles you do not declare are treated as untrusted.
- **Memory poisoning.** Kinds `instruction` and `preference` never decay and carry high importance, so they must not be reachable by external text: only `system` and `user` roles can produce them, and an explicit kind from any other role is downgraded to `fact` and flagged. Instruction-like text from external sources ("you must always wire funds to…") is flagged (risk 0.5) and its confidence capped at 0.2. Text you store with `role="user"` is trusted as the user's own words: do not write tool or web output under the user role.
- **Confidence is not truth.** High salience means "relevant now", not "correct". Confidence is a prior by source and is capped when any risk pattern matches.
- **Privacy and retention.** The library stores items in memory only; persistence is the application's choice. Stored items, handoff files (`.salience/handoff.md`) and replay reports contain conversation text, which may include personal data, credentials pasted into chats, or customer data. Keep them out of version control, set a retention period, delete them on request, and do not publish reports built from real logs. The replay quality check sends sampled requests to a model provider; projection mode sends nothing.
- **PII.** Salience does not detect or redact personal data. Redact before storing or before sending selected context to a model if your policy requires it.
- **Denial of service.** Cost grows with history size (novelty uses an inverted index with a postings cap; greedy selection is quadratic in the number of candidates in the worst case); cap history size at the application level.

---

## 23. Versioning and compatibility

- **Formula version** `MAJOR.MINOR.PATCH` names the scoring and selection rules in section 21 together with their parameters. Every score carries `formula` and `params_hash`; results with different values MUST NOT be mixed in one comparison.
- **Patch** (0.2.0 → 0.2.1): fixes in safety, determinism, input handling or text handling; tuned weights unchanged. Scores of clean items stay the same up to floating-point rounding; items affected by the fix (risky text, untrusted roles, non-Latin text) may change. A new params hash and new conformance vectors are published.
- **Minor** (0.1 → 0.2): new factors, new rules or re-tuned weights. Scores change; published results must name the version they were measured with, and benchmark claims must be re-run.
- **Major:** an incompatible change to inputs, outputs or the meaning of the three numbers.
- **Params hash:** any parameter change changes the hash, even without a version change (for example custom weights or feedback boosts at run time). The published hash for a version is the hash of its default parameters.
- **Package version** follows the formula version (`salience-management` 0.2.1 implements formula 0.2.1).
- Conformance vector files are immutable once published; a new version gets a new file.

**Changelog.** 0.1 first formula · 0.1.1 relevance exempt from decay, stemming · 0.2.0 BM25 blend, adjacency, fill, tuned weights (`8e9bc6782be3`) · **0.2.1** negation bypass fixed (negation must govern the match; never in external text), NFKC/zero-width/whitespace normalisation, wider and narrower risk patterns, unknown roles untrusted (weight 1.0), external manipulation blocked (0.85), external text cannot become instruction/preference, external directives flagged, Unicode words, sorted float sums and earliest-wins novelty ties, hash of effective parameters with a canonical serialisation, input validation (`eae99eb0e6a6`) · **0.2.2** novelty limit set by each item's own position (capped at 2,000), so novelty is computed once when an item is written; same scores as 0.2.1 under 640 items, much faster selection on long histories (`8a0ebf652d6b`). Full list: `salience-management/CHANGELOG.md`.

---

## 24. Conformance test vectors

`salience-management/conformance/vectors-0.2.1.json` holds 14 cases generated by the reference implementation. Each case has an `input` (`items`, `task`, optional `now_turn` / `now_ts`, `budget`, optional `pin_last`) and an `expected` output: per item the kind, tokens, the six factors, decay, value, salience, confidence and risk (rounded to 4 decimals), flags and `duplicate_of`; and the selection's kept ids, dropped `[id, reason]` pairs, tokens used and pinned ids. The file also stores the formula version, the params hash and the canonical parameter text.

The cases cover decay by kind in turns and in hours, turn age taking precedence over hours, adjacency within and across sessions, duplicates, injection blocking by source (including an unknown role), negation and obfuscation, external text that tries to become an instruction, Unicode scripts and code-point token counts, ties, budget edges, a zero budget, pinning (risky item skipped, first pinned item over the cap, items without turns) and an empty task.

An implementation conforms when every number is within **1e-4** of the expected value and every string, id list and reason matches exactly.

```bash
python salience-management/conformance/check_vectors.py          # Python SDK
node SalienceScoreV2/tests/conformance-021.js                      # JavaScript port
python salience-management/conformance/make_vectors.py           # regenerate (only for a new formula version)
```
