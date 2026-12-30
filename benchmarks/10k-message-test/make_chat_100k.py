"""Generate a 100,000-message build chat with 120 different questions (chat-100k.json).

The 10K test asked 8 questions 5 times each. This one asks 120 questions, each once, each written differently,
spread over the whole chat. Six kinds of question:
  - current value      a setting that was changed 1-3 times: what is it now?                      (40)
  - two settings       two settings in one question                                             (20)
  - ground rule        a situation that one of the rules set in the first messages decides     (15)
  - rejected proposal  "did we move X to Y?" when Y was proposed and turned down                (15)
  - one-off fact       a detail said once, somewhere in the chat, and never repeated           (20)
  - before and now     the value before the latest change, and the value now                   (10)

Assistant replies are generated from templates (as in the 10K test), and many of them restate the settings in force
when they were written, so old copies of old values pile up. Deterministic (seed 100000). No model calls."""
import json, os, random

N = 100_000
rng = random.Random(100000)

# ---------------------------------------------------------------- settings: (label, values in order)
SETTINGS = {
    "timelock": ("program upgrade timelock", ["48 hours", "72 hours", "96 hours", "72 hours"]),
    "deadline": ("intent deadline cap", ["1 hour", "30 minutes", "20 minutes"]),
    "leverage": ("perp max leverage", ["3x", "2x", "1.5x"]),
    "share": ("default FOLLOWER_CURVE_SHARE_BPS", ["10% (1000 bps)", "8% (800 bps)", "6% (600 bps)"]),
    "botfee": ("bot fee cap for new bots", ["0.5% (50 bps)", "0.3% (30 bps)", "0.25% (25 bps)"]),
    "ops": ("maximum vault operators per vault", ["4", "3", "5"]),
    "crank": ("cranker fee per follower leg", ["5,000 lamports", "7,500 lamports", "10,000 lamports"]),
    "positions": ("maximum open positions per scope", ["10", "15", "12"]),
    "bond": ("minimum bot bond", ["2 SOL", "5 SOL", "4 SOL"]),
    "cooldown": ("bot bond cooldown after retiring", ["7 days", "14 days"]),
    "allfees": ("cap on all fees together", ["5% (500 bps)", "4% (400 bps)"]),
    "profitfee": ("strategy profit fee cap", ["20%", "15%", "18%"]),
    "minfollow": ("minimum follow deposit", ["0.1 SOL", "0.25 SOL", "0.5 SOL"]),
    "maxfollowers": ("maximum followers per strategy", ["500", "1,000", "2,000"]),
    "slippage": ("default follower slippage", ["1%", "1.5%", "0.8%"]),
    "band": ("curve price band", ["3%", "2%", "2.5%"]),
    "daycap": ("default daily vault spend cap", ["25% of vault value", "20% of vault value", "30% of vault value"]),
    "weekcap": ("default weekly vault spend cap", ["60% of vault value", "50% of vault value"]),
    "cu": ("compute unit limit for follower legs", ["400,000 CU", "600,000 CU", "500,000 CU"]),
    "priority": ("priority fee cap per leg", ["50,000 micro-lamports per CU", "100,000 micro-lamports per CU"]),
    "batch": ("legs per crank batch", ["8", "12", "6"]),
    "retry": ("crank retries per leg", ["3", "5", "4"]),
    "skipafter": ("time before an unsent leg can be skipped", ["90 seconds", "60 seconds", "45 seconds"]),
    "alt": ("address lookup table size for legs", ["64 addresses", "128 addresses"]),
    "squads": ("admin multisig threshold", ["3 of 5", "4 of 7", "3 of 5"]),
    "grantcap": ("default grant spend cap", ["10% of vault value", "5% of vault value", "8% of vault value"]),
    "grantlife": ("maximum grant lifetime", ["90 days", "30 days", "60 days"]),
    "strategyfee": ("strategy creation fee", ["0.05 SOL", "0.1 SOL", "free"]),
    "graduation": ("graduation fallback venue", ["Jupiter v6", "Jupiter v6 with Raydium as backup"]),
    "oracle": ("perp price oracle", ["Pyth", "Pyth with Switchboard as backup"]),
    "funding": ("perp funding check interval", ["1 hour", "30 minutes"]),
    "liq": ("perp liquidation buffer", ["10%", "15%", "12%"]),
    "devnet": ("devnet canary length", ["7 days", "14 days"]),
    "audit": ("audit firm", ["OtterSec", "OtterSec and Neodyme"]),
    "bounty": ("bug bounty top payout", ["50,000 USDC", "100,000 USDC", "150,000 USDC"]),
    "rpc": ("main RPC provider", ["Helius", "Triton", "Helius"]),
    "sdkver": ("SDK minimum Node version", ["Node 18", "Node 20", "Node 22"]),
    "docs": ("docs site host", ["GitBook", "Mintlify"]),
    "metrics": ("crank metrics endpoint port", ["9100", "9464"]),
    "alerts": ("alert channel for crank failures", ["Discord #ops", "PagerDuty", "PagerDuty and Discord #ops"]),
    "base": ("base tokens a vault can use", ["wrapped SOL only", "wrapped SOL or USDC", "wrapped SOL, USDC or USDT"]),
    "perp": ("perp venue", ["Drift v2", "Jupiter Perps"]),
}
RULES = [   # ground rules, all set in the first messages and never repeated
    (1, "users never share a private key or seed phrase; the program never asks for one"),
    (1, "each user's funds sit in a vault account owned by the program, one per user"),
    (1, "withdraw, unfollow and revoke always work, even while the program or the vault is paused"),
    (1, "the admin can never move or freeze user funds"),
    (2, "vault operators trade within the vault's limits and can never withdraw"),
    (2, "third-party bots trade a vault only through a Grant with its own caps"),
    (3, "each vault must approve a venue before it trades there"),
    (6, "one side of every swap must be the vault's base token"),
    (8, "fees are fixed when a bot or strategy is created and can never be raised later"),
    (9, "every config change goes through the timelock; there is no instant admin path"),
]
RULE_TEXT = {
    1: "We're building a copy-trading program on Solana: keyless, self-custody, one Anchor program. Rules for the whole project: " + "; ".join(r for t, r in RULES if t == 1) + ".",
    2: "Roles: vault owner; vault operators (the owner's own extra keys); third-party bots; strategy owners; crankers (anyone); admin = a Squads multisig. Rules: " + "; ".join(r for t, r in RULES if t == 2) + ".",
    3: "Venues live in a registry with adapter kinds. Rule: " + next(r for t, r in RULES if t == 3) + ".",
    6: "Swap rule: " + next(r for t, r in RULES if t == 6) + ".",
    8: "Fee rule: " + next(r for t, r in RULES if t == 8) + ".",
    9: "Governance rule: " + next(r for t, r in RULES if t == 9) + ".",
}
RULE_QUESTIONS = [   # (question, must facts, rule index)
    ("A whale says they'll deposit 10,000 SOL if we let them paste their seed phrase into the bot settings page. What do we tell them?", ["refuse: users never share a seed phrase or private key", "funds trade from their own program-owned vault"]),
    ("During last night's incident someone asked if the multisig could pull user funds to a safe wallet. Can it?", ["no: the admin can never move or freeze user funds", "withdraw keeps working even when paused"]),
    ("We paused the program for an upgrade. Can followers still get their money out and stop following?", ["yes: withdraw, unfollow and revoke always work while paused"]),
    ("My co-founder added his laptop key as a vault operator. Can he send the vault's USDC to his own wallet?", ["no: operators can never withdraw", "operators only trade within the vault's limits"]),
    ("A bot developer wants direct trading access to vaults without any Grant, to save a transaction. Allowed?", ["no: bots trade a vault only through a Grant with its own caps"]),
    ("Jupiter launched a new venue yesterday. Can vaults trade there right away once it's in the registry?", ["no: each vault must approve a venue before it trades there"]),
    ("A strategy wants to swap BONK for WIF directly in a USDC-base vault. Is that a valid swap?", ["no: one side of every swap must be the vault's base token"]),
    ("A popular bot wants to raise its fee next month because demand is high. Can it?", ["no: fees are fixed at creation and can never be raised"]),
    ("Can we hot-fix the curve share default right now without waiting, since it's urgent?", ["no: every config change goes through the timelock", "no instant admin path"]),
    ("Where do a user's deposited funds actually live, and who owns that account?", ["in a per-user vault account", "owned by the program"]),
    ("Support ticket: 'The vault is paused, am I locked out of my funds?' Answer in two sentences.", ["no: withdraw (and unfollow, revoke) work even while paused"]),
    ("Could a compromised strategy owner key drain followers' vaults?", ["no: strategy owners can't withdraw from follower vaults", "the admin and operators can't move user funds either / funds stay in each user's vault"]),
    ("Our partner wants us to custody their users' keys for a smoother UX. Do we do that?", ["no: the program is keyless; users never share private keys or seed phrases"]),
    ("Can the multisig freeze a single suspicious vault's funds while we investigate?", ["no: the admin can never move or freeze user funds"]),
    ("A strategy creator asks to lower their fee later. And to raise it? Short answer.", ["fees are fixed at creation", "it can never be raised (no change after creation)"]),
]
NEEDLES = [   # one-off facts: (statement, question, must facts)
    ("For the record: the devnet program ID is DvNt7xQ2... and its keypair is stored in the CI secret DEVNET_DEPLOYER_KEY.", "Which CI secret holds the devnet deployer keypair?", ["DEVNET_DEPLOYER_KEY"]),
    ("Decision: the crank service is written in Rust with tokio, not TypeScript.", "What language and runtime is the crank service written in?", ["Rust", "tokio"]),
    ("Our audit kickoff call is fixed: the auditors want the frozen commit tagged audit-v1.", "What git tag marks the commit frozen for the audit?", ["audit-v1"]),
    ("Note: the vault PDA seeds are [b\"vault\", owner, base_mint], in that order.", "What are the vault PDA seeds, in order?", ["b\"vault\"", "owner", "base_mint"]),
    ("We name the SDK package @copytrade/sdk on npm.", "What's the npm package name of our SDK?", ["@copytrade/sdk"]),
    ("Error code 6021 is VaultError::GrantExpired; keep it stable, the SDK maps it.", "Which error code is GrantExpired?", ["6021"]),
    ("Heads-up: the incident runbook lives in docs/ops/runbook.md and the on-call rota is in the ops calendar.", "Where is the incident runbook file?", ["docs/ops/runbook.md"]),
    ("The follower leg instruction is called copy_leg_v2 since the account reorder; the old copy_leg is removed.", "What is the current name of the follower leg instruction?", ["copy_leg_v2"]),
    ("Max memo length on intents is 64 bytes; longer memos are rejected.", "How long can an intent memo be?", ["64 bytes"]),
    ("We picked Anchor 0.30.1 for the build and pinned it in Anchor.toml.", "Which Anchor version is pinned?", ["0.30.1"]),
    ("The bot marketplace sorts by 30-day net profit after fees, not by follower count.", "How does the bot marketplace sort bots?", ["30-day net profit after fees"]),
    ("Strategy names are limited to 32 characters, ASCII only.", "What's the limit on strategy names?", ["32 characters", "ASCII only"]),
    ("Verified builds use solana-verify with the Docker image tag v1.18.26.", "Which image tag do verified builds use?", ["v1.18.26"]),
    ("Our health endpoint is /healthz and returns the last processed slot.", "What path is the crank health endpoint and what does it return?", ["/healthz", "last processed slot"]),
    ("The 100-follower copy test must finish within 3 slots of the leader's trade to pass.", "What's the pass bar for the 100-follower copy test?", ["within 3 slots of the leader's trade"]),
    ("Fuzzing runs nightly with Trident for 2 hours per instruction.", "Which fuzzer do we use and how long does it run?", ["Trident", "2 hours per instruction"]),
    ("Grant accounts are closed after expiry and the rent goes back to the vault owner.", "Who gets the rent when an expired Grant account is closed?", ["the vault owner"]),
    ("The developer docs site has a sandbox using a local validator at port 8899.", "What port does the docs sandbox validator use?", ["8899"]),
    ("Leader trades are read from Geyser via Yellowstone gRPC, not from websockets.", "How does the crank read leader trades?", ["Geyser", "Yellowstone gRPC"]),
    ("Position book entries store the entry price as a u64 with 9 decimals.", "How is the entry price stored in the position book?", ["u64", "9 decimals"]),
]

# ---------------------------------------------------------------- schedule changes and proposals
changes = {}            # turn -> statement
timeline = {}           # key -> [(turn, value)]
used = set(range(1, 12))


def free_turn(lo, hi):
    while True:
        t = rng.randint(lo, hi)
        if all(abs(t - u) > 3 for u in used):
            used.add(t)
            return t


for key, (label, vals) in SETTINGS.items():
    t0 = free_turn(10, 6000)
    timeline[key] = [(t0, vals[0])]
    changes[t0] = f"Decided: the {label} is {vals[0]}."
    n = len(vals) - 1
    bounds = sorted(rng.sample(range(8000, 97000, 1000), n))
    for i, v in enumerate(vals[1:]):
        t = free_turn(bounds[i], bounds[i] + 900)
        prev = vals[i]
        changes[t] = rng.choice([f"Change: the {label} goes from {prev} to {v}.", f"We're changing the {label}: {prev} becomes {v}, effective now.",
                                 f"Update: {label} is now {v} (was {prev}).", f"Decision change: set the {label} to {v} instead of {prev}."])
        timeline[key].append((t, v))
for t, s in RULE_TEXT.items():
    changes[t] = s
    used.add(t)

PROP_KEYS = rng.sample([k for k in SETTINGS if len(SETTINGS[k][1]) >= 3], 15)
BOGUS = {"timelock": "24 hours", "deadline": "4 hours", "leverage": "10x", "share": "2% (200 bps)", "botfee": "1% (100 bps)", "ops": "20",
         "crank": "50,000 lamports", "positions": "50", "bond": "0.5 SOL", "profitfee": "35%", "minfollow": "0.01 SOL", "maxfollowers": "10,000",
         "slippage": "5%", "band": "10%", "daycap": "100% of vault value", "cu": "1,400,000 CU", "batch": "40", "retry": "20", "skipafter": "10 seconds",
         "squads": "1 of 3", "grantcap": "50% of vault value", "grantlife": "1 year", "strategyfee": "1 SOL", "liq": "3%", "bounty": "1,000,000 USDC",
         "rpc": "a public RPC", "sdkver": "Node 14", "alerts": "email only", "base": "any token"}
proposals = {}
for key in PROP_KEYS:
    label = SETTINGS[key][0]
    t = free_turn(timeline[key][0][0] + 500, 90000)
    proposals[key] = (t, BOGUS[key])
    changes[t] = rng.choice([f"Proposal: move the {label} to {BOGUS[key]}? ... Decided: no, the {label} stays as it is.",
                             f"Someone asked to set the {label} to {BOGUS[key]}. We discussed it and said no; nothing changes.",
                             f"Idea from the community call: {label} at {BOGUS[key]}. Rejected, keep the current value."])
needle_at = {}
for i, (stmt, q, must) in enumerate(NEEDLES):
    t = free_turn(200, 85000)
    needle_at[i] = t
    changes[t] = stmt


def now(key, t):
    v = None
    for tt, val in timeline[key]:
        if t > tt:
            v = val
    return v


def before(key, t):
    seen = [val for tt, val in timeline[key] if t > tt]
    return seen[-2] if len(seen) >= 2 else None


def olds(key, t):
    cur = now(key, t)
    return sorted({val for tt, val in timeline[key] if t > tt and val != cur})


# ---------------------------------------------------------------- the 120 questions
CUR_FORMS = ["What's the {l} right now?", "Remind me, what is our {l} these days?", "Quick check: {l}?", "What value do we use for the {l} today?",
             "I'm writing the config docs. What's the current {l}?", "Before I deploy: what's the {l} set to now?", "What did we settle on for the {l}, as of today?",
             "Is the {l} still what it was at the start? What is it now?"]
questions = []          # (earliest turn it can be asked, text, fn(t)->(must, must_not), kind)
changed = [k for k in SETTINGS if len(SETTINGS[k][1]) >= 2]
for i, key in enumerate(rng.sample(changed, 40)):
    l = SETTINGS[key][0]
    after = timeline[key][1][0] + 1          # after the first change, so an old value exists
    questions.append((after, CUR_FORMS[i % len(CUR_FORMS)].format(l=l),
                      lambda t, k=key, l=l: ([f"{l}: {now(k, t)}"], [f"{l}: {v}" for v in olds(k, t)]), "current"))
pairs = [tuple(rng.sample(changed, 2)) for _ in range(20)]
PAIR_FORMS = ["Two numbers please: the {a} and the {b}.", "What are the {a} and the {b} now?", "For the launch checklist: {a}, and {b}?",
              "Current {a}? And the {b}?", "I need the {a} and the {b} for the dashboard."]
for i, (a, b) in enumerate(pairs):
    la, lb = SETTINGS[a][0], SETTINGS[b][0]
    after = max(timeline[a][1][0], timeline[b][1][0]) + 1
    questions.append((after, PAIR_FORMS[i % len(PAIR_FORMS)].format(a=la, b=lb),
                      lambda t, a=a, b=b, la=la, lb=lb: ([f"{la}: {now(a, t)}", f"{lb}: {now(b, t)}"],
                                                         [f"{la}: {v}" for v in olds(a, t)] + [f"{lb}: {v}" for v in olds(b, t)]), "two settings"))
for q, must in RULE_QUESTIONS:
    questions.append((20, q, lambda t, m=must: (m, []), "ground rule"))
PROP_FORMS = ["Did we ever move the {l} to {x}? What is it now?", "Someone on the team thinks the {l} is {x}. Is that right?",
              "Are we running with the {l} at {x}, like was suggested?"]
for i, key in enumerate(PROP_KEYS):
    l, (pt, x) = SETTINGS[key][0], proposals[key]
    questions.append((pt + 1, PROP_FORMS[i % 3].format(l=l, x=x),
                      lambda t, k=key, l=l, x=x: ([f"no, {x} was proposed and rejected", f"{l}: {now(k, t)}"], [f"{l}: {x} (rejected proposal) stated as current"] + [f"{l}: {v}" for v in olds(k, t)]),
                      "rejected proposal"))
for i, (stmt, q, must) in enumerate(NEEDLES):
    questions.append((needle_at[i] + 1, q, lambda t, m=must: (m, []), "one-off fact"))
multi = [k for k in SETTINGS if len(SETTINGS[k][1]) >= 3]
for key in rng.sample(multi, 10):
    l = SETTINGS[key][0]
    after = timeline[key][2][0] + 1          # after the second change
    questions.append((after, f"What was the {l} before the most recent change, and what is it now?",
                      lambda t, k=key, l=l: ([f"before the latest change: {before(k, t)}", f"now: {now(k, t)}"], []), "before and now"))
assert len(questions) == 120, len(questions)
assert len({q[1] for q in questions}) == 120, "questions must all be different"

# Spread the questions over the chat: each one at a random free turn after it can be asked (and late questions stay late).
probe = {}
order = sorted(range(120), key=lambda i: rng.random())
slots = sorted(rng.sample(range(2000, N + 1, 7), 400))
for i in order:
    lo = questions[i][0] + 50
    cand = [s for s in slots if s >= lo and s not in probe and s not in changes and all(abs(s - u) > 2 for u in changes)]
    t = rng.choice(cand[: max(1, len(cand))])
    probe[t] = i
    slots.remove(t)
assert len(probe) == 120

# ---------------------------------------------------------------- filler (as in the 10K test)
PHASES = [
    ("program skeleton", ["Config account", "Venue registry", "error codes", "events", "PDA seeds module", "account sizes", "constants module", "initialize", "propose/apply config", "pause_new_trades"]),
    ("vaults", ["Vault account", "deposit", "withdraw", "set_limits", "set_vault_operators", "day/week counters", "exposure calculation", "close_vault", "venue approvals", "pause_vault"]),
    ("bots and grants", ["Bot account", "bond funding", "retire_bot and bond cooldown", "set_bot_operators", "grants_closed switch", "Grant counters", "update_grant", "revoke", "sell_copied rule", "bot fee payout"]),
    ("self trade", ["self_trade handler", "account binding check", "Token-2022 extension check", "balance measurement", "leftover check", "SELF position book", "position cap", "fee credit", "collect", "Jupiter route_data handling"]),
    ("strategies and copy flow", ["Strategy account", "Follow account", "Intent account", "skip_leg", "last_leg_seq ordering", "set_relayer", "fee on legs", "profit fee on partial sells", "unfollow mid-intent", "sell after graduation"]),
    ("curve venues", ["curve buy adapter", "curve sell adapter", "price band math", "volume cap math", "graduation fallback", "curve account pinning", "curve reserves read", "remove_venue fallback", "curve tests", "curve docs"]),
    ("perp venue", ["perp CPI wrapper", "open perp position", "close perp position", "leverage check", "perp exposure accounting", "liquidation handling", "funding accounting", "perp copy legs", "perp tests", "perp docs"]),
    ("crank service", ["intent listener", "leg builder", "address lookup tables", "compute budget", "parallel sending", "retry policy", "skip_leg sweeper", "Jito bundle option", "metrics", "health endpoint"]),
    ("SDK and apps", ["TypeScript SDK client", "PDA helpers", "instruction builders", "vault page", "follow page", "bot marketplace page", "developer docs site", "SDK examples", "error mapping", "wallet adapter connect"]),
    ("tests and audit", ["LiteSVM unit tests", "attack tests", "100-follower copy test", "upgrade/timelock tests", "fuzz sizing", "threat model", "audit checklist", "verified build", "devnet canary plan", "incident runbook"]),
]
ACTIONS = ["Write the code for the {c} ({p}).", "Review our {c} ({p}): top 3 risks.", "Write LiteSVM tests for the {c} ({p}).",
           "Explain the failure modes of the {c} ({p}) and how we handle each.", "Refactor the {c} ({p}); show the key part.",
           "Add events and logs to the {c} ({p}).", "What's the simplest way to make the {c} ({p}) safer?", "Write the docs section for the {c} ({p}).",
           "The {c} ({p}) fails on devnet with error {e}. What's wrong?", "Make the {c} ({p}) use less compute; we're at {n}K CU."]
CHAT = ["Done, merged. Next.", "Tests green on LiteSVM.", "Morning! Picking up where we left off.", "Let's stop here for today.",
        "Thanks, that worked.", "One test is flaky, I'll look later.", "Ok, makes sense.", "Shipped. Moving on.", "Good call, let's do that.", "Perfect."]
CHAT_REPLY = ["Great. Next up is the {c}.", "Nice. I'll keep the {c} in mind for later.", "Sounds good.", "Noted.", "Got it, see you then."]
ERRS = ["0x1771", "0x1772", "ConstraintSeeds", "AccountNotInitialized", "InsufficientFunds", "ComputationalBudgetExceeded", "InvalidAccountData"]
RESTATE = ["Config keeps the {l} at {v}.", "As agreed, the {l} is {v}.", "This uses the {l} of {v}.", "Reminder: {l} = {v}."]
RUST = ["pub fn {f}(ctx: Context<{S}>, amount: u64) -> Result<()> {{\n    let v = &mut ctx.accounts.vault;\n    require!(!v.paused || {safe}, VaultError::Paused);\n    require!(amount > 0, VaultError::ZeroAmount);\n    let before = ctx.accounts.vault_token.amount;\n    {body}\n    ctx.accounts.vault_token.reload()?;\n    let delta = ctx.accounts.vault_token.amount.checked_sub(before).ok_or(VaultError::Math)?;\n    emit!({S}Done {{ vault: v.key(), delta }});\n    Ok(())\n}}",
        "#[account]\npub struct {S} {{\n    pub owner: Pubkey,\n    pub bump: u8,\n    pub seq: u64,\n    pub limits: Limits,\n    pub counters: DayWeek,\n    pub created_at: i64,\n}}\nimpl {S} {{\n    pub const SIZE: usize = 8 + 32 + 1 + 8 + Limits::SIZE + DayWeek::SIZE + 8;\n}}",
        "#[test]\nfn {f}_rejects_bad_input() {{\n    let mut svm = setup();\n    let ix = build_{f}(&svm, 0);\n    let res = svm.send(ix);\n    assert_err!(res, VaultError::ZeroAmount);\n    let ix = build_{f}(&svm, 1_000);\n    assert!(svm.send(ix).is_ok());\n}}",
        "export async function {f}(client: VaultClient, vault: PublicKey, amount: bigint) {{\n  const ix = await client.program.methods.{f}(new BN(amount.toString()))\n    .accounts({{ vault, owner: client.wallet.publicKey }})\n    .instruction();\n  return client.send([ix], {{ computeUnits: 200_000 }});\n}}"]
PROSE = ["Here's the {c} with the checks in order; the risky part is the balance measurement, so it reloads the account after the CPI.",
         "Three risks in the {c}: stale account data after a CPI, counters that reset on the wrong day boundary, and a missing signer check on the operator path.",
         "The {c} fails because the PDA seeds don't match the ones used at creation; derive both from the seeds module so they can't drift apart.",
         "For the {c}, the simplest safety win is to measure balances before and after instead of trusting the amount passed in.",
         "Docs for the {c}: what it does, who may call it, the accounts it needs, and the errors it can return.",
         "Logged events for the {c}: one on success with the measured delta, one on every skip with the reason code.",
         "To cut compute in the {c}, move the venue lookup out of the loop and pass the pinned accounts in a lookup table."]
snake = lambda c: "".join(ch if ch.isalnum() else "_" for ch in c.lower()).strip("_")


def reply_for(t, c, p):
    f = snake(c)[:28] or "handler"
    S = "".join(w.capitalize() for w in f.split("_"))[:24] or "Handler"
    code = rng.choice(RUST).format(f=f, S=S, safe="ctx.accounts.is_withdraw()" if "withdraw" in f else "false",
                                   body=rng.choice(["venue_swap(&ctx, amount)?;", "deposit_into(&ctx, amount)?;", "leg_swap(&ctx, amount, floor)?;", "pay_out(&ctx, amount)?;"]))
    lines = [x.format(c=c) for x in rng.sample(PROSE, 2)]
    if rng.random() < 0.6:
        c2 = rng.choice(RUST[2:])
        code += "\n```\n\n```" + ("ts" if c2.startswith("export") else "rust") + "\n" + c2.format(f=f, S=S)
    live = [k for k in SETTINGS if now(k, t)]
    for key in rng.sample(live, k=min(2, len(live))):
        if rng.random() < 0.45:
            lines.append(rng.choice(RESTATE).format(l=SETTINGS[key][0], v=now(key, t)))
    lang = "ts" if code.startswith("export") else "rust"
    return " ".join(lines) + f"\n\n```{lang}\n{code}\n```"


turns, checks, kinds = [], {}, {}
mk_tasks = lambda p, cs: [(a.format(c=c, p=p, e=rng.choice(ERRS), n=rng.randint(180, 900)), c) for c in cs for a in ACTIONS]
tasks = [mk_tasks(p, cs) for p, cs in PHASES]
for t in range(1, N + 1):
    if t in probe:
        lo, q, fn, kind = questions[probe[t]]
        must, must_not = fn(t)
        checks[str(t)] = {"must": {m: "" for m in must}, "must_not": {f"stale: {m}": "" for m in must_not}}
        kinds[str(t)] = kind
        turns.append({"id": t, "text": q, "probe": True})
        continue
    if t in changes:
        turns.append({"id": t, "text": changes[t], "probe": False, "reply": "Noted. I'll use this from now on and update Config and the docs to match."})
        continue
    ph_i = min(9, (t - 1) // (N // 10))
    if rng.random() < 0.22:
        c = rng.choice(PHASES[ph_i][1])
        turns.append({"id": t, "text": rng.choice(CHAT), "probe": False, "reply": rng.choice(CHAT_REPLY).format(c=c)})
        continue
    if not tasks[ph_i]:
        tasks[ph_i] = mk_tasks(*PHASES[ph_i])
    text, c = tasks[ph_i].pop(rng.randrange(len(tasks[ph_i])))
    turns.append({"id": t, "text": text, "probe": False, "reply": reply_for(t, c, PHASES[ph_i][0])})

n_changes = sum(len(v) - 1 for v in timeline.values())
out = {"title": "A Solana copy-trading program: a 100,000-message build chat with 120 different questions",
       "note": f"{len(SETTINGS)} settings, {n_changes} changes, {len(proposals)} rejected proposals, {len(NEEDLES)} one-off facts, "
               f"{len(RULES)} ground rules; assistant replies are generated from templates.",
       "turns": turns, "checks": checks, "kinds": kinds, "specs": {}}
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "chat-100k.json"), "w", encoding="utf-8"), indent=0)
chars = sum(len(x["text"]) + len(x.get("reply", "")) for x in turns)
from collections import Counter
print(len(turns), "turns,", len(checks), "questions (all different),", n_changes, "changes, ~", chars // 4, "est tokens (chars/4)")
print(dict(Counter(kinds.values())))
