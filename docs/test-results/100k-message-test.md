# Test: one 100,000-message project chat

30 December 2026. One generated project chat of **100,000 messages** (about 18 million tokens by the chars/4 estimate, far more than any context window), with **120 different questions** spread over it. This answers a fair criticism of the [10,000-message test](10k-message-test.md): its 40 questions were 8 questions asked 5 times each.

## The chat and the questions

- **42 settings** changed **72 times** along the way, **15 rejected proposals** (a value that is in the chat but was never in force), **20 one-off facts** said once and never repeated, and **10 ground rules** set at the start.
- **120 questions**, each asked once, graded against the values in force at that message (180 facts in all): 40 current, 20 two settings, 10 before and now, 15 ground rule, 15 rejected proposal, 20 one-off fact. The first is at message 6,550, the last at 99,531; most are after message 50,000.
- Generator: [`make_chat_100k.py`](../../benchmarks/10k-message-test/make_chat_100k.py) (seed 100000). The assistant replies in the history come from templates, not a model.

## Setups

All answers by **DeepSeek V4.1 Flash** (thinking off), the same system prompt, every call stateless. Each answer is graded **three times by DeepSeek V4 Pro** (low thinking), blind to the setup; the majority counts. Every setup answers every question twice: with the answer rule of the 10,000-message test, and with a strict rule that adds: *"Answer only from the conversation shown above … Before you answer, find every decision, rule and current value in the conversation that bears on the question and state each one in full … If something was never decided, say it was not decided."*

- **Newest messages only:** the newest messages up to ~180K tokens (Claude's count; about 114K DeepSeek tokens).
- **Running summary + newest messages:** a summary rewritten by the AI every 250 messages (398 rewrites over the chat), plus the newest messages, within ~50K tokens.
- **Plain vector search:** the all-MiniLM-L6-v2 embedding model on the PC, best matches within ~50K tokens.
- **Salience 0.2.2:** Salience scores the whole history on the PC and sends up to ~50K tokens. No AI calls to pick.
- **Salience improved:** the same, plus meaning search (the same MiniLM model) and a boost for user messages the assistant confirmed as decisions. Settings fixed before the run, as in the 10,000-message test.

## Results

### Answer rule of the 10,000-message test

| Setup | Fully correct (of 120) | Facts present (of 180) | Outdated value stated as current | Judges agreed 3/3 | Avg input tokens per answer | Cost of 120 answers* |
|---|---|---|---|---|---|---|
| Newest messages only | **63** | 121 | 2 | 102 / 120 | 114K | **$2.06** |
| Running summary + newest messages | **117** | 177 | 0 | 120 / 120 | 24K | $0.44 + $4.08 for summaries = **$4.52** |
| Plain vector search (MiniLM) | **107** | 165 | 7 | 118 / 120 | 32K | **$0.58** |
| Salience 0.2.2 | **117** | 177 | 0 | 117 / 120 | 32K | **$0.59** |
| Salience improved (meaning search + marked decisions) | **117** | 177 | 0 | 118 / 120 | 33K | **$0.59** |

| Setup | current (40) | two settings (20) | before and now (10) | ground rule (15) | rejected proposal (15) | one-off fact (20) |
|---|---|---|---|---|---|---|
| Newest messages only | 34 | 20 | 0 | 5 | 3 | 1 |
| Running summary + newest messages | 40 | 20 | 10 | 13 | 15 | 19 |
| Plain vector search (MiniLM) | 40 | 13 | 10 | 9 | 15 | 20 |
| Salience 0.2.2 | 40 | 20 | 10 | 13 | 15 | 19 |
| Salience improved (meaning search + marked decisions) | 39 | 20 | 10 | 13 | 15 | 20 |

### Strict answer rule

| Setup | Fully correct (of 120) | Facts present (of 180) | Outdated value stated as current | Judges agreed 3/3 | Avg input tokens per answer | Cost of 120 answers* |
|---|---|---|---|---|---|---|
| Newest messages only | **46** | 109 | 2 | 101 / 120 | 114K | **$2.06** |
| Running summary + newest messages | **118** | 178 | 0 | 118 / 120 | 24K | $0.44 + $4.08 for summaries = **$4.52** |
| Plain vector search (MiniLM) | **104** | 161 | 8 | 118 / 120 | 32K | **$0.59** |
| Salience 0.2.2 | **116** | 176 | 0 | 117 / 120 | 32K | **$0.59** |
| Salience improved (meaning search + marked decisions) | **118** | 179 | 0 | 118 / 120 | 33K | **$0.60** |

| Setup | current (40) | two settings (20) | before and now (10) | ground rule (15) | rejected proposal (15) | one-off fact (20) |
|---|---|---|---|---|---|---|
| Newest messages only | 25 | 19 | 0 | 1 | 1 | 0 |
| Running summary + newest messages | 40 | 20 | 10 | 14 | 15 | 19 |
| Plain vector search (MiniLM) | 40 | 13 | 10 | 7 | 14 | 20 |
| Salience 0.2.2 | 40 | 20 | 10 | 12 | 15 | 19 |
| Salience improved (meaning search + marked decisions) | 40 | 20 | 10 | 13 | 15 | 20 |

\* List price from DeepSeek's own token counts: $0.15 in / $0.60 out per million tokens, no caching. The summary rewrites read 21.7M tokens and wrote 1.4M. DeepSeek charged $15.37 for the whole run, grading and a one-question trial included.

## What this shows, and what it doesn't

- **Salience tied the running summary on accuracy** (117 of 120 each with the first rule; 118 for the summary and Salience improved with the strict rule, 116 for Salience 0.2.2). Salience did not beat the summary.
- **At about a seventh of the cost.** The summary's answers are smaller (about 24K tokens against Salience's 32K), but keeping the summary current took 398 AI calls ($4.08). Salience picks on the PC with no AI calls. Over this chat, with 120 questions, Salience cost $0.59 against $4.52. The summary would only come out cheaper with about 3,400 or more questions per 100,000 messages. With prompt caching, every setup's cost drops, by different amounts.
- **Plain vector search is not enough** (107 and 104). It missed early ground rules and gave an outdated value as current 7-8 times. Salience never did.
- **Keeping only the newest messages fails** (63 and 46): it got 1 of 20 one-off facts and lost most ground rules, while reading the most tokens.
- **The stricter answer rule** helped the summary and Salience improved by one answer and hurt the newest-only setup badly.
- **Why Salience 0.2.2 missed:** two were real gaps in the pick (the fuzzer fact at message 69,788, which Salience improved found, and the hot-fix rule at 35,124). One is arguable ("can a creator lower their fee?": the chat says fees are fixed at creation and can never be raised; the judges expected no change at all, the AI said lowering is fine, and the summary answered the same way). The others were split votes (2 of 3 judges) or a fine detail ("owned by the program's vault account" against "owned by the program").
- **Speed:** picking context took 18-29 s per question at 100,000 messages with 0.2.2 (0.2.1 took 79 s at 10,000).
- **Question quality.** The 120 question texts are all different, and so are their 120 expected answers; none is asked twice. They are not fully independent: the 40 "current" questions cover 40 different settings, but the "two settings" and "before and now" questions ask about those same settings again later (one setting is asked about 5 times, at different points in the chat), the 15 ground-rule questions cover 10 rules in different words, and the wording comes from a few templates. Expected answers come from the chat's own timeline. **One question is flawed:** "A strategy creator asks to lower their fee later" expects "no change after creation", but the chat only says fees can never be *raised*. Without it (of 119): first rule summary 117, Salience 116, Salience improved 117, vector 106, newest 62; strict rule summary 118, Salience 116, Salience improved 118, vector 104, newest 46. The conclusion does not change.
- **Limits:** one generated chat, one run per setup, one model family for answers and grading. The assistant replies are templates, which are easy to summarise. Differences of 1-3 answers are within run-to-run noise.

## Check it, or run it again

Every answer and every vote is in [`runs/q100k.jsonl`](../../benchmarks/10k-message-test/runs/q100k.jsonl), the summaries in `runs/summaries-q100k.jsonl`, the run log (pick time per question) in `runs/log-q100k.txt`. `python score_100k.py` prints these tables. `python make_chat_100k.py` rebuilds the exact chat that was tested: `chat-100k.json`, SHA-256 `c7b07ddcf0b4f411302ca1a5a1c121b7a718a63dfc31028a365cc38710f90a76`. To run it yourself with a DeepSeek API key: `python make_chat_100k.py`, `python pre_embed.py` (optional, embeds once), then `python run_100k.py` (see the [benchmark README](../../benchmarks/10k-message-test/README.md)).

## Every question and every verdict

Y = fully correct, N = not, with the first answer rule / the strict rule. "Msg" is the message where the question is asked.

| Msg | Kind | Question | Newest | Summary | Vector | Salience | Improved |
|---|---|---|---|---|---|---|---|
| 6,550 | ground rule | Can the multisig freeze a single suspicious vault's funds while we investigate? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 7,978 | ground rule | A bot developer wants direct trading access to vaults without any Grant, to save a transaction. Allowed? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 15,125 | ground rule | A popular bot wants to raise its fee next month because demand is high. Can it? | N/N | Y/Y | Y/Y | Y/Y | Y/N |
| 19,367 | rejected proposal | Someone on the team thinks the maximum open positions per scope is 50. Is that right? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 19,955 | current | I'm writing the config docs. What's the current alert channel for crank failures? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 20,417 | ground rule | Could a compromised strategy owner key drain followers' vaults? | N/N | N/Y | N/N | N/Y | N/Y |
| 24,659 | one-off fact | Who gets the rent when an expired Grant account is closed? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 26,451 | rejected proposal | Did we ever move the default grant spend cap to 50% of vault value? What is it now? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 28,131 | one-off fact | Where is the incident runbook file? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 29,923 | ground rule | Support ticket: 'The vault is paused, am I locked out of my funds?' Answer in two sentences. | N/N | Y/Y | N/N | Y/Y | Y/Y |
| 31,071 | ground rule | My co-founder added his laptop key as a vault operator. Can he send the vault's USDC to his own wallet? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 32,520 | current | What value do we use for the graduation fallback venue today? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 35,124 | ground rule | Can we hot-fix the curve share default right now without waiting, since it's urgent? | N/Y | Y/Y | N/N | Y/N | Y/Y |
| 35,334 | current | Is the base tokens a vault can use still what it was at the start? What is it now? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 35,439 | current | Before I deploy: what's the bot fee cap for new bots set to now? | N/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 38,869 | rejected proposal | Are we running with the maximum grant lifetime at 1 year, like was suggested? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 42,565 | current | Before I deploy: what's the default FOLLOWER_CURVE_SHARE_BPS set to now? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 43,405 | rejected proposal | Someone on the team thinks the default FOLLOWER_CURVE_SHARE_BPS is 2% (200 bps). Is that right? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 44,469 | current | I'm writing the config docs. What's the current compute unit limit for follower legs? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 46,968 | two settings | What are the bot bond cooldown after retiring and the perp liquidation buffer now? | Y/Y | Y/Y | N/N | Y/Y | Y/Y |
| 47,339 | current | Is the admin multisig threshold still what it was at the start? What is it now? | N/N | Y/Y | Y/Y | Y/Y | N/Y |
| 47,388 | one-off fact | What's the pass bar for the 100-follower copy test? | N/N | N/N | Y/Y | Y/Y | Y/Y |
| 47,892 | rejected proposal | Are we running with the main RPC provider at a public RPC, like was suggested? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 48,270 | rejected proposal | Someone on the team thinks the maximum followers per strategy is 10,000. Is that right? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 48,522 | ground rule | A whale says they'll deposit 10,000 SOL if we let them paste their seed phrase into the bot settings page. What do we tell them? | N/N | Y/Y | N/N | Y/Y | Y/Y |
| 50,125 | current | What value do we use for the cap on all fees together today? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 52,386 | ground rule | A strategy creator asks to lower their fee later. And to raise it? Short answer. | Y/N | N/N | Y/N | Y/N | N/N |
| 52,925 | current | Quick check: perp venue? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 53,464 | current | What did we settle on for the default follower slippage, as of today? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 54,682 | two settings | Current curve price band? And the perp venue? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 55,144 | ground rule | During last night's incident someone asked if the multisig could pull user funds to a safe wallet. Can it? | N/N | Y/Y | Y/N | Y/Y | Y/Y |
| 55,158 | current | Quick check: main RPC provider? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 55,515 | current | Quick check: perp max leverage? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 57,727 | current | What did we settle on for the audit firm, as of today? | N/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 58,070 | current | What's the default grant spend cap right now? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 58,567 | ground rule | Where do a user's deposited funds actually live, and who owns that account? | N/N | Y/Y | N/N | N/N | Y/Y |
| 58,861 | current | What did we settle on for the bot bond cooldown after retiring, as of today? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 59,036 | ground rule | We paused the program for an upgrade. Can followers still get their money out and stop following? | N/N | Y/Y | N/N | Y/Y | Y/Y |
| 59,232 | current | Remind me, what is our cranker fee per follower leg these days? | N/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 60,891 | one-off fact | How long can an intent memo be? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 61,822 | current | What did we settle on for the curve price band, as of today? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 62,669 | ground rule | A strategy wants to swap BONK for WIF directly in a USDC-base vault. Is that a valid swap? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 62,907 | two settings | I need the perp price oracle and the maximum followers per strategy for the dashboard. | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 63,194 | rejected proposal | Are we running with the compute unit limit for follower legs at 1,400,000 CU, like was suggested? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 63,390 | current | What's the default daily vault spend cap right now? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 63,705 | current | Before I deploy: what's the perp price oracle set to now? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 63,747 | before and now | What was the strategy creation fee before the most recent change, and what is it now? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 64,531 | two settings | I need the strategy profit fee cap and the bot fee cap for new bots for the dashboard. | Y/Y | Y/Y | N/N | Y/Y | Y/Y |
| 65,126 | one-off fact | What are the vault PDA seeds, in order? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 65,413 | two settings | Current default daily vault spend cap? And the audit firm? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 66,302 | rejected proposal | Someone on the team thinks the perp liquidation buffer is 3%. Is that right? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 66,834 | two settings | What are the perp price oracle and the perp liquidation buffer now? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 69,067 | rejected proposal | Did we ever move the program upgrade timelock to 24 hours? What is it now? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 69,788 | one-off fact | Which fuzzer do we use and how long does it run? | Y/N | Y/Y | Y/Y | N/N | Y/Y |
| 71,489 | ground rule | Jupiter launched a new venue yesterday. Can vaults trade there right away once it's in the registry? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 72,448 | two settings | What are the perp max leverage and the audit firm now? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 74,114 | before and now | What was the program upgrade timelock before the most recent change, and what is it now? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 74,317 | one-off fact | What port does the docs sandbox validator use? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 74,429 | current | I'm writing the config docs. What's the current program upgrade timelock? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 75,332 | current | What value do we use for the strategy creation fee today? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 75,871 | two settings | Current bot bond cooldown after retiring? And the strategy profit fee cap? | Y/Y | Y/Y | N/N | Y/Y | Y/Y |
| 77,915 | one-off fact | Which Anchor version is pinned? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 78,097 | before and now | What was the default follower slippage before the most recent change, and what is it now? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 78,559 | current | Before I deploy: what's the default weekly vault spend cap set to now? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 78,846 | rejected proposal | Did we ever move the maximum vault operators per vault to 20? What is it now? | N/N | Y/Y | Y/N | Y/Y | Y/Y |
| 79,028 | two settings | Two numbers please: the devnet canary length and the maximum open positions per scope. | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 79,294 | one-off fact | What git tag marks the commit frozen for the audit? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 79,378 | current | What value do we use for the SDK minimum Node version today? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 79,833 | one-off fact | Which CI secret holds the devnet deployer keypair? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 79,861 | two settings | Two numbers please: the address lookup table size for legs and the admin multisig threshold. | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 80,127 | current | Is the time before an unsent leg can be skipped still what it was at the start? What is it now? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 80,379 | current | Remind me, what is our legs per crank batch these days? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 80,722 | one-off fact | How does the crank read leader trades? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 80,827 | two settings | Two numbers please: the default FOLLOWER_CURVE_SHARE_BPS and the docs site host. | Y/N | Y/Y | N/N | Y/Y | Y/Y |
| 81,576 | two settings | For the launch checklist: default weekly vault spend cap, and bug bounty top payout? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 83,669 | two settings | I need the default daily vault spend cap and the perp price oracle for the dashboard. | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 84,257 | rejected proposal | Did we ever move the default daily vault spend cap to 100% of vault value? What is it now? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 84,565 | rejected proposal | Are we running with the base tokens a vault can use at any token, like was suggested? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 85,055 | two settings | I need the cranker fee per follower leg and the base tokens a vault can use for the dashboard. | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 85,482 | current | Is the crank retries per leg still what it was at the start? What is it now? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 87,036 | current | I'm writing the config docs. What's the current minimum follow deposit? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 87,330 | one-off fact | What's the limit on strategy names? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 87,491 | one-off fact | Which error code is GrantExpired? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 87,533 | two settings | For the launch checklist: default follower slippage, and maximum grant lifetime? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 87,582 | one-off fact | Which image tag do verified builds use? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 88,268 | rejected proposal | Someone on the team thinks the crank retries per leg is 20. Is that right? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 88,310 | current | Remind me, what is our perp liquidation buffer these days? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 88,520 | before and now | What was the maximum followers per strategy before the most recent change, and what is it now? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 89,598 | one-off fact | What path is the crank health endpoint and what does it return? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 89,913 | before and now | What was the SDK minimum Node version before the most recent change, and what is it now? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 90,746 | ground rule | Our partner wants us to custody their users' keys for a smoother UX. Do we do that? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 90,788 | current | Is the docs site host still what it was at the start? What is it now? | N/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 91,012 | one-off fact | How is the entry price stored in the position book? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 91,572 | one-off fact | What language and runtime is the crank service written in? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 91,796 | one-off fact | What is the current name of the follower leg instruction? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 91,915 | one-off fact | What's the npm package name of our SDK? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 91,943 | one-off fact | How does the bot marketplace sort bots? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 91,992 | current | What did we settle on for the minimum bot bond, as of today? | N/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 92,034 | current | What's the maximum followers per strategy right now? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 92,671 | two settings | Two numbers please: the intent deadline cap and the SDK minimum Node version. | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 93,217 | current | Quick check: priority fee cap per leg? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 93,371 | before and now | What was the alert channel for crank failures before the most recent change, and what is it now? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 93,448 | before and now | What was the time before an unsent leg can be skipped before the most recent change, and what is it now? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 93,546 | current | Remind me, what is our maximum grant lifetime these days? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 93,945 | current | Quick check: strategy profit fee cap? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 94,918 | current | Remind me, what is our bug bounty top payout these days? | Y/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 95,226 | two settings | For the launch checklist: docs site host, and legs per crank batch? | Y/Y | Y/Y | N/N | Y/Y | Y/Y |
| 96,052 | two settings | What are the perp price oracle and the program upgrade timelock now? | Y/Y | Y/Y | N/N | Y/Y | Y/Y |
| 96,094 | two settings | Current devnet canary length? And the main RPC provider? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 96,164 | before and now | What was the minimum bot bond before the most recent change, and what is it now? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 96,500 | two settings | For the launch checklist: docs site host, and intent deadline cap? | Y/Y | Y/Y | N/N | Y/Y | Y/Y |
| 97,186 | rejected proposal | Did we ever move the time before an unsent leg can be skipped to 10 seconds? What is it now? | N/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 97,984 | before and now | What was the intent deadline cap before the most recent change, and what is it now? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 98,033 | current | Before I deploy: what's the devnet canary length set to now? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 98,215 | current | What value do we use for the maximum vault operators per vault today? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 98,418 | current | What's the intent deadline cap right now? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 98,677 | before and now | What was the main RPC provider before the most recent change, and what is it now? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 98,803 | rejected proposal | Are we running with the strategy creation fee at 1 SOL, like was suggested? | N/N | Y/Y | Y/Y | Y/Y | Y/Y |
| 99,111 | current | What's the maximum open positions per scope right now? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
| 99,531 | current | I'm writing the config docs. What's the current address lookup table size for legs? | Y/Y | Y/Y | Y/Y | Y/Y | Y/Y |
