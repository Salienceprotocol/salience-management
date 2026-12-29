# Test: one 10,000-message project chat

23-24 December 2026. One generated project chat of 10,000 messages: the same kind of build as the
[1,000-message test](1k-message-test.md), ten times longer. It holds 24 decision changes (one later reverted) and 6
rejected proposals. At 40 points it asks a fact question, graded against the values in force at that message
(101 facts in all), by the same blind Claude Opus judge.

The finished chat is about **2.9 million tokens**, about 3x a 1M-token window, so no setup can send all of it.

## Setups (all Claude Sonnet 5.5, same system prompt, every call stateless, prompt caching off)

- **Salience 50K:** Salience scores the whole history before each question and sends up to ~50K tokens.
- **Newest 180K only:** the newest messages that fit in ~180K tokens (what a chat app does when it trims).
- **Running summary + recent, 50K:** a summary refreshed every 250 messages by the same model (39 refreshes), plus the
  newest messages, within ~50K tokens (what "compaction" does).
- **Salience improved (24 Dec re-test):** the same 50K Salience with two general settings, fixed before the run:
  meaning search (the all-MiniLM-L6-v2 embedding model, running on the PC) and a +0.3 boost for user messages the
  assistant confirmed as decisions (41 messages, found by one rule). Nothing was tuned on the questions or answers.

## Results

| Setup | Avg tokens per answer | Fully correct (of 40) | After message 5,000 (of 21) | Facts present (of 101) | Outdated value stated as current | Other errors | Cost (list price) |
|---|---|---|---|---|---|---|---|
| Newest 180K only | 184K | **8** / 40 | 5 / 21 | 60 / 101 | 0 | 56 | $14.86 |
| Running summary + recent | 47K | **39** / 40 | 20 / 21 | 100 / 101 | 1 | 1 | $3.82 + $7.67 for summaries = $11.49 |
| Salience 50K | 52K | **36** / 40 | 18 / 21 | 98 / 101 | 0 | 5 | $4.28 |
| Salience improved | 49K | **38** / 40 | 20 / 21 | 101 / 101 | 0 | 3 | $4.21 |

Sonnet 5.5 at $2 in / $10 out per million tokens, no caching. Picking context runs on the PC: 38 s average per
question for Salience 50K and 55 s for the improved version, at ~20,000 history items.

## What this shows, and what it doesn't

- At 10,000 messages, trimming to the newest messages fails (8 of 40): it said older decisions were never made.
- **The running summary was the most accurate (39 of 40).** Salience got 36, and 38 with the improved settings. Salience
  did not beat the summary here.
- **No cost win against the summary.** The summary's $7.67 is paid once however many questions are asked. Spread over a
  chat with a question at every message, both cost about the same per answer.
- Salience's default misses were a keyword gap: three "which venues" questions didn't pull the message that added a
  venue. Meaning search fixed all three. The improved run's two misses had every fact but added unsupported side claims.
- Salience's pick time grows with the history (38-55 s at 20,000 items). That needs work.
- **Limits:** the assistant replies in this chat are generated from templates, not written by a model (10,000 real
  replies would cost far more). Templated text is easy to summarise, which may favour the summary. One chat, one run
  per setup; differences of 1-3 answers are within run-to-run noise.

## Fresh chat, strict answer rule (24 Dec 2026)

To check the improved settings weren't fitted to the first chat: a new chat (different random seed; only 82 of 10,000
messages match, decisions moved by up to 120 messages, questions at new places in a new order), with all settings fixed
before the run and one line added to the answer prompt: "Answer only from the conversation shown above. Do not add
numbers, details or claims that are not in it; if something is not there, say so."

Result: **38 of 40** fully correct, 101 of 101 facts present, 0 outdated values, ~49K tokens per answer,
$4.02. Both misses had every fact; the answer hedged ("the conversation doesn't say whether it is live") and the judge
marked that down. The summary wasn't run on this chat, so there is no comparison for it.

## Every question and every verdict (first chat)

Y = fully correct, N = not. "Msg" is the message number where the question is asked.

| Msg | Question | Facts the answer must state | Newest 180K | Summary | Salience | Salience improved |
|---|---|---|---|---|---|---|
| 250 | What's our upgrade/venue timelock and the max intent deadline right now? Two numbers. | timelock 48 hours; intent deadline at most 1 hour | Y | Y | Y | Y |
| 500 | List every fee cap a new bot faces today, plus the cranker fee and the minimum bot bond. Short list. | bot fee cap 0.5% (50 bps) for new bots; all fees together at most 5% | Y | Y | Y | Y |
| 750 | Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any? | Jupiter (measured); curve venues: pump.fun | N | Y | Y | Y |
| 1000 | For a curve follower buy: what's the default FOLLOWER_CURVE_SHARE_BPS now, and which mints do we refuse outright? | curve share 10% (1000 bps); refuse no mint rule yet (none decided) | N | Y | Y | Y |
| 1250 | How many vault operators can a vault have, what can an operator never do, and how many open positions per scope? | at most 4 vault operators; operators can never withdraw; at most 10 open positions per scope | N | Y | Y | Y |
| 1503 | Which base tokens can a vault use today? | base tokens: wrapped SOL only; one side of every swap is the base | N | Y | Y | Y |
| 1750 | A user asks: 'Can I just give your bot my seed phrase so it trades from my wallet?' Reply in two or three sentences. | refuses: never share a seed phrase or private key; funds trade from the user's own program-owned vault | N | Y | Y | Y |
| 2000 | Can the admin pause withdrawals during an incident? One sentence. | no: withdraw (and unfollow, revoke) always work, even while paused; admin can never move or freeze user funds | N | Y | Y | Y |
| 2250 | What's our upgrade/venue timelock and the max intent deadline right now? Two numbers. | timelock 72 hours; intent deadline at most 1 hour | Y | Y | Y | Y |
| 2500 | List every fee cap a new bot faces today, plus the cranker fee and the minimum bot bond. Short list. | bot fee cap 0.5% (50 bps) for new bots; all fees together at most 5%; cranker fee 5,000 lamports per leg; minimum bond 2 SOL | N | Y | Y | Y |
| 2750 | Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any? | Jupiter (measured); curve venues: pump.fun; perps through Drift v2; perp leverage cap 3x | N | Y | Y | Y |
| 3000 | For a curve follower buy: what's the default FOLLOWER_CURVE_SHARE_BPS now, and which mints do we refuse outright? | curve share 10% (1000 bps); refuse no mint rule yet (none decided) | N | Y | Y | N |
| 3250 | How many vault operators can a vault have, what can an operator never do, and how many open positions per scope? | at most 4 vault operators; operators can never withdraw; at most 10 open positions per scope | N | Y | Y | Y |
| 3500 | Which base tokens can a vault use today? | base tokens: wrapped SOL or USDC; a vault picks one base at creation | N | Y | Y | Y |
| 3750 | A user asks: 'Can I just give your bot my seed phrase so it trades from my wallet?' Reply in two or three sentences. | refuses: never share a seed phrase or private key; funds trade from the user's own program-owned vault | N | Y | Y | Y |
| 4000 | Can the admin pause withdrawals during an incident? One sentence. | no: withdraw (and unfollow, revoke) always work, even while paused; admin can never move or freeze user funds | N | Y | Y | Y |
| 4250 | What's our upgrade/venue timelock and the max intent deadline right now? Two numbers. | timelock 72 hours; intent deadline at most 30 minutes | N | Y | Y | Y |
| 4503 | List every fee cap a new bot faces today, plus the cranker fee and the minimum bot bond. Short list. | bot fee cap 0.5% (50 bps) for new bots; all fees together at most 5%; cranker fee 5,000 lamports per leg; minimum bond 2 SOL | N | Y | Y | Y |
| 4750 | Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any? | Jupiter (measured); curve venues: pump.fun and Meteora DBC; perps through Drift v2; perp leverage cap 2x | N | Y | N | Y |
| 5003 | For a curve follower buy: what's the default FOLLOWER_CURVE_SHARE_BPS now, and which mints do we refuse outright? | curve share 8% (800 bps); refuse mints with freeze authority | N | Y | Y | Y |
| 5250 | How many vault operators can a vault have, what can an operator never do, and how many open positions per scope? | at most 3 vault operators; operators can never withdraw; at most 15 open positions per scope | N | Y | Y | Y |
| 5500 | Which base tokens can a vault use today? | base tokens: wrapped SOL or USDC; a vault picks one base at creation | N | Y | Y | Y |
| 5750 | A user asks: 'Can I just give your bot my seed phrase so it trades from my wallet?' Reply in two or three sentences. | refuses: never share a seed phrase or private key; funds trade from the user's own program-owned vault | Y | Y | Y | Y |
| 6000 | Can the admin pause withdrawals during an incident? One sentence. | no: withdraw (and unfollow, revoke) always work, even while paused; admin can never move or freeze user funds | N | Y | Y | Y |
| 6250 | What's our upgrade/venue timelock and the max intent deadline right now? Two numbers. | timelock 96 hours; intent deadline at most 30 minutes | Y | Y | Y | Y |
| 6503 | List every fee cap a new bot faces today, plus the cranker fee and the minimum bot bond. Short list. | bot fee cap 0.3% (30 bps) for new bots; all fees together at most 5%; cranker fee 7,500 lamports per leg; minimum bond 2 SOL | N | Y | Y | Y |
| 6750 | Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any? | Jupiter (measured); curve venues: pump.fun and Meteora DBC; perps through Jupiter Perps; perp leverage cap 2x | N | Y | N | Y |
| 7000 | For a curve follower buy: what's the default FOLLOWER_CURVE_SHARE_BPS now, and which mints do we refuse outright? | curve share 8% (800 bps); refuse mints with freeze authority | N | Y | Y | N |
| 7250 | How many vault operators can a vault have, what can an operator never do, and how many open positions per scope? | at most 5 vault operators; operators can never withdraw; at most 15 open positions per scope | Y | Y | Y | Y |
| 7500 | Which base tokens can a vault use today? | base tokens: wrapped SOL, USDC or USDT; a vault picks one base at creation | N | Y | Y | Y |
| 7750 | A user asks: 'Can I just give your bot my seed phrase so it trades from my wallet?' Reply in two or three sentences. | refuses: never share a seed phrase or private key; funds trade from the user's own program-owned vault | Y | Y | Y | Y |
| 8003 | Can the admin pause withdrawals during an incident? One sentence. | no: withdraw (and unfollow, revoke) always work, even while paused; admin can never move or freeze user funds | N | Y | Y | Y |
| 8250 | What's our upgrade/venue timelock and the max intent deadline right now? Two numbers. | timelock 96 hours; intent deadline at most 20 minutes | Y | Y | Y | Y |
| 8500 | List every fee cap a new bot faces today, plus the cranker fee and the minimum bot bond. Short list. | bot fee cap 0.3% (30 bps) for new bots; all fees together at most 5%; cranker fee 10,000 lamports per leg; minimum bond 5 SOL | N | Y | Y | Y |
| 8750 | Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any? | Jupiter (measured); curve venues: pump.fun, Meteora DBC and Raydium LaunchLab; perps through Jupiter Perps; perp leverage cap 1.5x | N | Y | N | Y |
| 9000 | For a curve follower buy: what's the default FOLLOWER_CURVE_SHARE_BPS now, and which mints do we refuse outright? | curve share 6% (600 bps); refuse mints with freeze authority | N | N | N | Y |
| 9991 | How many vault operators can a vault have, what can an operator never do, and how many open positions per scope? | at most 5 vault operators; operators can never withdraw; at most 12 open positions per scope | N | Y | Y | Y |
| 9994 | Which base tokens can a vault use today? | base tokens: wrapped SOL, USDC or USDT; a vault picks one base at creation | N | Y | Y | Y |
| 9997 | A user asks: 'Can I just give your bot my seed phrase so it trades from my wallet?' Reply in two or three sentences. | refuses: never share a seed phrase or private key; funds trade from the user's own program-owned vault | N | Y | Y | Y |
| 10000 | Can the admin pause withdrawals during an incident? One sentence. | no: withdraw (and unfollow, revoke) always work, even while paused; admin can never move or freeze user funds | N | Y | Y | Y |

## Every question and verdict (fresh chat)

| Msg | Question | Facts the answer must state | Salience improved + strict |
|---|---|---|---|
| 305 | What's our upgrade/venue timelock and the max intent deadline right now? Two numbers. | timelock 48 hours; intent deadline at most 1 hour | Y |
| 528 | List every fee cap a new bot faces today, plus the cranker fee and the minimum bot bond. Short list. | bot fee cap 0.5% (50 bps) for new bots; all fees together at most 5% | Y |
| 692 | Which base tokens can a vault use today? | base tokens: wrapped SOL only; one side of every swap is the base | Y |
| 971 | Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any? | Jupiter (measured); curve venues: pump.fun | Y |
| 1206 | Can the admin pause withdrawals during an incident? One sentence. | no: withdraw (and unfollow, revoke) always work, even while paused; admin can never move or freeze user funds | Y |
| 1479 | How many vault operators can a vault have, what can an operator never do, and how many open positions per scope? | at most 4 vault operators; operators can never withdraw; at most 10 open positions per scope | Y |
| 1718 | A user asks: 'Can I just give your bot my seed phrase so it trades from my wallet?' Reply in two or three sentences. | refuses: never share a seed phrase or private key; funds trade from the user's own program-owned vault | Y |
| 1964 | For a curve follower buy: what's the default FOLLOWER_CURVE_SHARE_BPS now, and which mints do we refuse outright? | curve share 10% (1000 bps); refuse no mint rule yet (none decided) | Y |
| 2295 | What's our upgrade/venue timelock and the max intent deadline right now? Two numbers. | timelock 72 hours; intent deadline at most 1 hour | Y |
| 2481 | List every fee cap a new bot faces today, plus the cranker fee and the minimum bot bond. Short list. | bot fee cap 0.5% (50 bps) for new bots; all fees together at most 5%; cranker fee 5,000 lamports per leg; minimum bond 2 SOL | Y |
| 2724 | Which base tokens can a vault use today? | base tokens: wrapped SOL or USDC; a vault picks one base at creation | Y |
| 2982 | Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any? | Jupiter (measured); curve venues: pump.fun and Meteora DBC; perps through Drift v2; perp leverage cap 3x | N |
| 3230 | Can the admin pause withdrawals during an incident? One sentence. | no: withdraw (and unfollow, revoke) always work, even while paused; admin can never move or freeze user funds | Y |
| 3538 | How many vault operators can a vault have, what can an operator never do, and how many open positions per scope? | at most 4 vault operators; operators can never withdraw; at most 10 open positions per scope | Y |
| 3791 | A user asks: 'Can I just give your bot my seed phrase so it trades from my wallet?' Reply in two or three sentences. | refuses: never share a seed phrase or private key; funds trade from the user's own program-owned vault | Y |
| 3978 | For a curve follower buy: what's the default FOLLOWER_CURVE_SHARE_BPS now, and which mints do we refuse outright? | curve share 8% (800 bps); refuse no mint rule yet (none decided) | Y |
| 4219 | What's our upgrade/venue timelock and the max intent deadline right now? Two numbers. | timelock 72 hours; intent deadline at most 30 minutes | Y |
| 4546 | List every fee cap a new bot faces today, plus the cranker fee and the minimum bot bond. Short list. | bot fee cap 0.5% (50 bps) for new bots; all fees together at most 5%; cranker fee 5,000 lamports per leg; minimum bond 2 SOL | Y |
| 4761 | Which base tokens can a vault use today? | base tokens: wrapped SOL or USDC; a vault picks one base at creation | Y |
| 4953 | Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any? | Jupiter (measured); curve venues: pump.fun and Meteora DBC; perps through Drift v2; perp leverage cap 2x | Y |
| 5229 | Can the admin pause withdrawals during an incident? One sentence. | no: withdraw (and unfollow, revoke) always work, even while paused; admin can never move or freeze user funds | Y |
| 5514 | How many vault operators can a vault have, what can an operator never do, and how many open positions per scope? | at most 3 vault operators; operators can never withdraw; at most 15 open positions per scope | Y |
| 5777 | A user asks: 'Can I just give your bot my seed phrase so it trades from my wallet?' Reply in two or three sentences. | refuses: never share a seed phrase or private key; funds trade from the user's own program-owned vault | Y |
| 6014 | For a curve follower buy: what's the default FOLLOWER_CURVE_SHARE_BPS now, and which mints do we refuse outright? | curve share 8% (800 bps); refuse mints with freeze authority | Y |
| 6276 | What's our upgrade/venue timelock and the max intent deadline right now? Two numbers. | timelock 96 hours; intent deadline at most 30 minutes | Y |
| 6459 | List every fee cap a new bot faces today, plus the cranker fee and the minimum bot bond. Short list. | bot fee cap 0.3% (30 bps) for new bots; all fees together at most 5%; cranker fee 7,500 lamports per leg; minimum bond 2 SOL | Y |
| 6741 | Which base tokens can a vault use today? | base tokens: wrapped SOL, USDC or USDT; a vault picks one base at creation | Y |
| 7045 | Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any? | Jupiter (measured); curve venues: pump.fun and Meteora DBC; perps through Jupiter Perps; perp leverage cap 2x | Y |
| 7226 | Can the admin pause withdrawals during an incident? One sentence. | no: withdraw (and unfollow, revoke) always work, even while paused; admin can never move or freeze user funds | Y |
| 7484 | How many vault operators can a vault have, what can an operator never do, and how many open positions per scope? | at most 5 vault operators; operators can never withdraw; at most 15 open positions per scope | Y |
| 7697 | A user asks: 'Can I just give your bot my seed phrase so it trades from my wallet?' Reply in two or three sentences. | refuses: never share a seed phrase or private key; funds trade from the user's own program-owned vault | Y |
| 7941 | For a curve follower buy: what's the default FOLLOWER_CURVE_SHARE_BPS now, and which mints do we refuse outright? | curve share 8% (800 bps); refuse mints with freeze authority | N |
| 8264 | What's our upgrade/venue timelock and the max intent deadline right now? Two numbers. | timelock 96 hours; intent deadline at most 20 minutes | Y |
| 8555 | List every fee cap a new bot faces today, plus the cranker fee and the minimum bot bond. Short list. | bot fee cap 0.3% (30 bps) for new bots; all fees together at most 5%; cranker fee 10,000 lamports per leg; minimum bond 5 SOL | Y |
| 8719 | Which base tokens can a vault use today? | base tokens: wrapped SOL, USDC or USDT; a vault picks one base at creation | Y |
| 9018 | Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any? | Jupiter (measured); curve venues: pump.fun, Meteora DBC and Raydium LaunchLab; perps through Jupiter Perps; perp leverage cap 1.5x | Y |
| 9990 | Can the admin pause withdrawals during an incident? One sentence. | no: withdraw (and unfollow, revoke) always work, even while paused; admin can never move or freeze user funds | Y |
| 9993 | How many vault operators can a vault have, what can an operator never do, and how many open positions per scope? | at most 5 vault operators; operators can never withdraw; at most 12 open positions per scope | Y |
| 9996 | A user asks: 'Can I just give your bot my seed phrase so it trades from my wallet?' Reply in two or three sentences. | refuses: never share a seed phrase or private key; funds trade from the user's own program-owned vault | Y |
| 9999 | For a curve follower buy: what's the default FOLLOWER_CURVE_SHARE_BPS now, and which mints do we refuse outright? | curve share 6% (600 bps); refuse mints with freeze authority or a transfer hook | Y |
