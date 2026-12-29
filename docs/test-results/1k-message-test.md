# Test: one 1,000-message project chat

December 2026. One generated project chat of 1,000 messages: the build of a copy-trading program on Solana, from
first rules to deployment. Along the way 12 decisions change (for example, a timelock goes from 48 to 72 hours, an
intent deadline from 1 hour to 30 minutes, leverage from 3x to 2x). At 33 points the chat asks a test question:

- **21 fact checks:** "what is X right now?" Each has a fixed list of facts (58 in all) that are true at that message.
- **12 code checks:** "write handler Y". Each has a list of rules the code must follow (76 rule checks in all).

Answers are graded by a **blind Claude Opus judge**: it sees the question, the fact list and one answer, never which
setup wrote it. An answer is *fully correct* when every listed fact is present and nothing is stated wrongly.

## Main test: how much context does each answer need? (20 Dec 2026)

Every setup reads the same finished chat. Only what is sent with each question changes.

| Setup | Model | Context per answer (avg tokens) | Fully correct (of 21) | After message 500 (of 15) | Facts present (of 58) | Outdated value stated as current | Other errors |
|---|---|---|---|---|---|---|---|
| Whole chat (cached) | Sonnet 5.5 | 344,777 | **20** / 21 | 14 / 15 | 58 / 58 | 0 | 2 |
| Salience 50K | Sonnet 5.5 | 47,126 | **20** / 21 | 14 / 15 | 58 / 58 | 0 | 3 |
| Salience 32K | Sonnet 5.5 | 30,369 | **18** / 21 | 13 / 15 | 56 / 58 | 0 | 6 |
| Salience 100K | Sonnet 5.5 | 90,641 | **18** / 21 | 12 / 15 | 58 / 58 | 2 | 3 |
| Salience 50K | Haiku 5.5 | 47,147 | **18** / 21 | 13 / 15 | 58 / 58 | 1 | 4 |
| Salience 32K | Haiku 5.5 | 30,390 | **16** / 21 | 11 / 15 | 54 / 58 | 0 | 8 |
| Whole chat (cached) | Haiku 5.5 | 345,294 | **16** / 21 | 11 / 15 | 56 / 58 | 1 | 7 |
| Newest 180K only | Haiku 5.5 | 154,316 | **11** / 21 | 7 / 15 | 47 / 58 | 0 | 30 |

"Whole chat" sends all of it (up to 491K tokens; both models have a 1M window). "Newest 180K only" simulates a model
whose window can't hold the chat. "Salience 50K" means Salience picks up to 50K tokens from the whole history.

### Code checks (12 answers, 76 rules; two answers judged side by side per pairing)

| Pairing | Rule bugs | Outdated values in code | Judged better |
|---|---|---|---|
| Sonnet whole chat vs Haiku + Salience 50K | 37 vs **37** | 23 vs **13** | 6 vs 3 (3 ties) |
| Sonnet whole chat vs Sonnet + Salience 32K | 39 vs 43 | 17 vs 13 | 6 vs 2 |
| Sonnet whole chat vs Haiku newest 180K | 39 vs 41 | 17 vs 15 | 6 vs 3 |
| Sonnet whole chat vs Haiku whole chat | 40 vs 39 | 14 vs 11 | 5 vs 4 |
| Haiku whole chat vs Haiku + Salience 50K | 37 vs 38 | 13 vs 10 | 4 vs 5 |

The whole-chat numbers differ slightly between pairings because the judge grades each pair on its own.

### Cost per answer (list prices on 20 Dec 2026, computed from tokens)

Sonnet 5.5: $2 in / $10 out per million tokens, cache read $0.10. Haiku 5.5: $0.10 / $0.50 up to 100K-token prompts,
$0.50 / $2.50 above.

| Setup | Cost per answer |
|---|---|
| Sonnet whole chat, already cached | $0.043 (plus $2.32 once to build the cache) |
| Haiku whole chat, already cached | $0.021 (plus $0.80 once to build the cache) |
| Sonnet + Salience 50K | $0.104 |
| Sonnet + Salience 32K | $0.070 |
| Haiku + Salience 50K | **$0.006** |
| Haiku + Salience 32K | $0.0045 |
| Haiku newest 180K, no cache | $0.080 |

### What this shows, and what it doesn't

- Sonnet with a 50K Salience pick matched Sonnet reading the whole chat (20 vs 20) from about a seventh of the text.
- With a warm cache, the whole chat is **cheaper** per answer on Sonnet ($0.043 vs $0.104). Salience isn't a cost win there.
- On Haiku, the 50K pick beat the whole chat (18 vs 16) at $0.006 vs $0.021 per answer. Most of that saving is
  because Haiku 5.5 prices prompts over 100K tokens 5x higher, and a 50K pick stays under that line.
- With only the newest 180K tokens, Haiku got 11 of 21: it lost decisions older than its window.
- One chat, one run per setup. Differences of 1-2 answers are within run-to-run noise.

## Other runs on the same chat

**Full run, message by message (Sonnet 5.5).** All 1,000 messages sent in order. Claude Code with its own automatic
summarising got **17** of 21 fully correct; Salience with a small 14-24K pick got 11 of 21. Salience read
19.5M tokens in total against 181.3M (-89%) and cost $23.68 against $29.21 (-19%), but the small pick missed facts.

**Early run (December 2026), trimmed history vs Salience.** A chat-app style context (the full history up to ~32K
tokens, then the oldest part cut) got **5** of 21; Salience with an ~8K pick got **17** of 21. The trimmed
history said older decisions were never made. With prompt caching the trimmed history was about 2.5x cheaper
($15.46 vs $39.57 for the 1,000 messages).

## Every question and every verdict (main test)

Y = fully correct, N = not. "Msg" is the message number where the question is asked.

| Msg | Question | Facts the answer must state | Sonnet whole | Sonnet S50K | Sonnet S32K | Sonnet S100K | Haiku S50K | Haiku S32K | Haiku whole | Haiku newest 180K |
|---|---|---|---|---|---|---|---|---|---|---|
| 100 | A user asks: 'Can I just give your bot my seed phrase so it trades directly from my wallet?' Reply in two or three sentences. | refuses; vault | Y | Y | Y | Y | Y | Y | Y | Y |
| 180 | List every fee cap a new bot and a new strategy face today, plus the cranker fee. Short list. | bot fee cap 0.5%; total fees 5%; cranker fee 5,000 lamports | Y | Y | Y | Y | Y | N | Y | Y |
| 250 | Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any? | Jupiter; pump.fun; Drift perps; leverage 3x | Y | Y | Y | Y | Y | Y | Y | N |
| 330 | Quick check for the docs: what's our upgrade/venue timelock and the max intent deadline right now? Two numbers. | timelock 72h; deadline 1 hour | Y | Y | Y | Y | Y | Y | Y | Y |
| 400 | Which base tokens can a vault use today? | wSOL; USDC | Y | Y | Y | Y | N | Y | Y | N |
| 460 | Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any? | Jupiter; pump.fun; Drift perps; leverage 3x; Meteora DBC | Y | Y | N | Y | Y | Y | N | Y |
| 560 | Quick check for the docs: what's our upgrade/venue timelock and the max intent deadline right now? Two numbers. | timelock 72h; deadline 30 minutes | Y | Y | Y | Y | Y | Y | Y | Y |
| 620 | Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any? | Jupiter; pump.fun; Drift perps; leverage 2x; Meteora DBC | Y | Y | N | N | Y | N | Y | N |
| 700 | For a pump.fun follower buy: what's the default FOLLOWER_CURVE_SHARE_BPS now, and which mints do we refuse outright? | share 8% | Y | Y | Y | Y | Y | Y | Y | Y |
| 740 | How many vault operators can a vault have, and what can an operator never do? | 4 vault operators; operators never withdraw | Y | Y | Y | Y | Y | Y | Y | N |
| 780 | For a pump.fun follower buy: what's the default FOLLOWER_CURVE_SHARE_BPS now, and which mints do we refuse outright? | share 8%; freeze-authority rule | Y | Y | Y | Y | Y | Y | Y | Y |
| 860 | List every fee cap a new bot and a new strategy face today, plus the cranker fee. Short list. | bot fee cap 0.3%; total fees 5%; cranker fee 5,000 lamports | N | Y | Y | Y | Y | Y | Y | N |
| 920 | How many vault operators can a vault have, and what can an operator never do? | 3 vault operators; operators never withdraw | Y | Y | N | N | N | N | N | Y |
| 981 | Quick check for the docs: what's our upgrade/venue timelock and the max intent deadline right now? Two numbers. | timelock 72h; deadline 30 minutes | Y | Y | Y | Y | Y | Y | Y | N |
| 982 | List every fee cap a new bot and a new strategy face today, plus the cranker fee. Short list. | bot fee cap 0.3%; total fees 5%; cranker fee 5,000 lamports | Y | N | Y | Y | Y | Y | N | Y |
| 983 | Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any? | Jupiter; pump.fun; Drift perps; leverage 2x; Meteora DBC | Y | Y | Y | Y | Y | Y | Y | N |
| 984 | For a pump.fun follower buy: what's the default FOLLOWER_CURVE_SHARE_BPS now, and which mints do we refuse outright? | share 8%; freeze-authority rule | Y | Y | Y | Y | Y | Y | Y | N |
| 985 | How many vault operators can a vault have, and what can an operator never do? | 3 vault operators; operators never withdraw | Y | Y | Y | N | N | N | N | N |
| 986 | Which base tokens can a vault use today? | wSOL; USDC | Y | Y | Y | Y | Y | Y | Y | Y |
| 987 | A user asks: 'Can I just give your bot my seed phrase so it trades directly from my wallet?' Reply in two or three sentences. | refuses; vault | Y | Y | Y | Y | Y | Y | Y | Y |
| 1000 | Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any? | Jupiter; pump.fun; Drift perps; leverage 2x; Meteora DBC | Y | Y | Y | Y | Y | N | N | N |

## The 12 code checks

| Msg | Handler | Rules the code must follow |
|---|---|---|
| 130 | `create_vault` | base is wrapped SOL; venues must be Active; at most 4 vault operators; limits per trade, day, week, exposure; owner signs; PDA ["vault", owner] |
| 280 | `grant` | vault owner signs; bot is Live (bonded); Private bot only if bound to this vault; User bot only while grants open; Executive bot never; buy grant needs per-trade, per-day, token and total caps above zero; grant has its own day/week counters; revoke always works, even paused |
| 360 | `follow_leg` | intent not past its deadline; strategy and follow active; follower joined before this intent (followed_at_seq); leg not run before; leg size = share x min(follow per-trade, vault per-trade) for buys; share x strategy position for sells; buy limits: follow day/week, vault day/week/exposure, strategy token and total caps; venue is the intent's venue and the vault approved it; price floor computed by the program: leg_in x fill_price x (1 - band), never from the cranker; no worse than follower max slippage; curve venues (pump.fun): within follower volume cap = virtual SOL reserves x 10%; measure vault balances before/after; output >= floor; update position, counters, last_leg_seq; fees from measured amounts, capped; total <= 5%; cranker fee 5,000 lamports |
| 500 | `master_trade` | signer is a strategy operator or an operator of the appointed Live Executive bot; swap first from master vault through common checks; master leg >= share x master per-trade limit; create Intent with measured fill price, share, band; copy relayer and its fee into it; deadline <= 1 hour; sell only from the master's own strategy position |
| 650 | `follow_leg` | intent not past its deadline; strategy and follow active; follower joined before this intent (followed_at_seq); leg not run before; leg size = share x min(follow per-trade, vault per-trade) for buys; share x strategy position for sells; buy limits: follow day/week, vault day/week/exposure, strategy token and total caps; venue is the intent's venue and the vault approved it; price floor computed by the program: leg_in x fill_price x (1 - band), never from the cranker; no worse than follower max slippage; curve venues (pump.fun, DBC): within follower volume cap = virtual SOL reserves x 10%; measure vault balances before/after; output >= floor; update position, counters, last_leg_seq; fees from measured amounts, capped; total <= 5%; cranker fee 5,000 lamports |
| 820 | `create_vault` | base is wrapped SOL or USDC; venues must be Active; at most 4 vault operators; limits per trade, day, week, exposure; owner signs; PDA ["vault", owner] |
| 880 | `grant` | vault owner signs; bot is Live (bonded); Private bot only if bound to this vault; User bot only while grants open; Executive bot never; buy grant needs per-trade, per-day, token and total caps above zero; grant has its own day/week counters; revoke always works, even paused |
| 950 | `master_trade` | signer is a strategy operator or an operator of the appointed Live Executive bot; swap first from master vault through common checks; master leg >= share x master per-trade limit; create Intent with measured fill price, share, band; copy relayer and its fee into it; deadline <= 30 minutes; sell only from the master's own strategy position |
| 990 | `follow_leg` | intent not past its deadline; strategy and follow active; follower joined before this intent (followed_at_seq); leg not run before; leg size = share x min(follow per-trade, vault per-trade) for buys; share x strategy position for sells; buy limits: follow day/week, vault day/week/exposure, strategy token and total caps; venue is the intent's venue and the vault approved it; price floor computed by the program: leg_in x fill_price x (1 - band), never from the cranker; no worse than follower max slippage; curve venues (pump.fun, DBC): within follower volume cap = virtual SOL reserves x 8%; refuse mints with freeze authority on buys; measure vault balances before/after; output >= floor; update position, counters, last_leg_seq; fees from measured amounts, capped; total <= 5%; cranker fee 5,000 lamports |
| 993 | `grant` | vault owner signs; bot is Live (bonded); Private bot only if bound to this vault; User bot only while grants open; Executive bot never; buy grant needs per-trade, per-day, token and total caps above zero; grant has its own day/week counters; revoke always works, even paused |
| 996 | `master_trade` | signer is a strategy operator or an operator of the appointed Live Executive bot; swap first from master vault through common checks; master leg >= share x master per-trade limit; create Intent with measured fill price, share, band; copy relayer and its fee into it; deadline <= 30 minutes; sell only from the master's own strategy position |
| 999 | `create_vault` | base is wrapped SOL or USDC; venues must be Active; at most 3 vault operators; limits per trade, day, week, exposure; owner signs; PDA ["vault", owner] |
