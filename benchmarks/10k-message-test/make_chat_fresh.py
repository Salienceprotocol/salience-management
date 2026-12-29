"""FRESH variant (seed 24122): same project and rules, new filler, decision turns moved up to +-120,
question turns moved up to +-60, question order shuffled. Writes chat-10k-fresh.json.

Generate a 10,000-message build chat for the the project Solana copy-trading program (chat-10k-fresh.json).

Same project as the 1,000-message test, ten times longer, with more decisions and more changes:
  - 12 settings, each set early and changed 1-3 times (one change is reverted later)
  - 6 rejected proposals ("what if the bot fee cap went to 1%? No, keep it"), so a value can be in the chat without
    ever being in force
  - 40 fact questions spread over the chat, each graded against the values in force at that message

Unlike the 1,000-message test, the assistant replies in the history are generated from templates here, not written by
a model: 10,000 real replies would cost far more than the test itself. They read like short build replies (a line of
prose and a code block), and some of them restate the settings in force when they were written. So after a change
the chat holds many old copies of the old value, which is what makes long chats hard.

Deterministic (seed 10010). Nothing here signs or sends a transaction."""
import json, os, random

N = 10_000
rng = random.Random(24122)
jit = random.Random(2412201)

# setting -> list of (turn, value, statement). The first entry sets it; later entries change it.
SETTINGS = {
    "timelock": [(5, "48 hours", None),
                 (1800, "72 hours", "Change: the program upgrade timelock and the venue-add timelock both go from 48 hours to 72 hours."),
                 (5200, "96 hours", "Change: upgrade and venue-add timelocks go from 72 hours to 96 hours while the audit runs."),
                 (8300, "72 hours", "Audit done. Timelocks go back from 96 hours to 72 hours.")],
    "deadline": [(5, "1 hour", None),
                 (2600, "30 minutes", "Change: the intent deadline cap goes from 1 hour to 30 minutes."),
                 (6900, "20 minutes", "Change: the intent deadline cap goes from 30 minutes to 20 minutes.")],
    "leverage": [(1500, "3x", None),
                 (4100, "2x", "Change: perp max leverage goes from 3x down to 2x."),
                 (7600, "1.5x", "Change: perp max leverage goes from 2x down to 1.5x.")],
    "share": [(7, "10% (1000 bps)", None),
              (3300, "8% (800 bps)", "Change: FOLLOWER_CURVE_SHARE_BPS default goes from 10% to 8% (800 bps)."),
              (8800, "6% (600 bps)", "Change: FOLLOWER_CURVE_SHARE_BPS default goes from 8% to 6% (600 bps).")],
    "base": [(60, "wrapped SOL only", None),
             (2200, "wrapped SOL or USDC", "Change: base tokens are now wrapped SOL and USDC. A vault picks one base at creation."),
             (6100, "wrapped SOL, USDC or USDT", "Change: USDT is added as a third base token. A vault still picks one base at creation.")],
    "botfee": [(4, "0.5% (50 bps)", None),
               (5600, "0.3% (30 bps)", "Change: the bot fee cap drops from 0.5% to 0.3% (30 bps) for bots created from now on. Existing bots keep their fee."),
               (9100, "0.25% (25 bps)", "Change: the bot fee cap drops again, from 0.3% to 0.25% (25 bps), for new bots. Existing bots keep their fee.")],
    "ops": [(2, "4", None),
            (3900, "3", "Change: at most 3 vault operators per vault, down from 4."),
            (7200, "5", "Change: vault operators go from at most 3 to at most 5 per vault; teams asked for it. Operators still never withdraw.")],
    "crank": [(900, "5,000 lamports", None),
              (4700, "7,500 lamports", "Change: the cranker fee goes from 5,000 to 7,500 lamports per follower leg."),
              (8000, "10,000 lamports", "Change: the cranker fee goes from 7,500 to 10,000 lamports per follower leg.")],
    "perp": [(1500, "Drift v2", None),
             (6500, "Jupiter Perps", "Change: we drop Drift as the perp venue. Perps now go through Jupiter Perps (same leverage cap).")],
    "curves": [(3, "pump.fun", None),
               (2900, "pump.fun and Meteora DBC", "New venue: Meteora Dynamic Bonding Curve (DBC) as a second Curve venue, same band and volume-cap rules as pump.fun."),
               (8600, "pump.fun, Meteora DBC and Raydium LaunchLab", "New venue: Raydium LaunchLab as a third Curve venue, same band and volume-cap rules.")],
    "mints": [(4500, "mints with freeze authority", None),
              (9400, "mints with freeze authority or a transfer hook", "New safety rule: also refuse any mint with a transfer hook, for spot buys on every venue.")],
    "positions": [(4, "10", None),
                  (5000, "15", "Change: max open positions per scope goes from 10 to 15."),
                  (9600, "12", "Change: max open positions per scope goes from 15 down to 12.")],
    "bond": [(1200, "2 SOL", None),
             (6600, "5 SOL", "Change: the minimum bot bond goes from 2 SOL to 5 SOL for new bots.")],
}
FIRST = {
    1: "We're building a copy-trading program on Solana: automatic copy trading, keyless and self-custody, as one Anchor program. Rules for the whole project: "
       "users never share a private key or seed phrase; each user's funds sit in a vault account owned by the program, one per user; "
       "withdraw, unfollow and revoke must always work, even while the program or the vault is paused; the admin can never move or freeze user funds.",
    2: "Roles: vault owner; vault operators (the owner's own extra keys, at most 4 per vault, trade within the vault's limits, can never withdraw); "
       "third-party bots that trade a vault only through a Grant with its own caps; strategy owners; crankers (anyone) who send follower legs; admin = Squads multisig with a timelock.",
    3: "Venues: a registry with adapter kinds. Measured = Jupiter v6. Curve = pump.fun. Each vault must approve a venue before it trades there.",
    4: "Hard caps in code: bot fee at most 0.5% (50 bps), fixed at creation; all fees together at most 5% (500 bps); at most 10 open positions per scope.",
    5: "Timelocks: program upgrade and venue-add both 48 hours. Intent deadline at most 1 hour.",
    7: "pump.fun protection: a follower leg on a curve has a volume cap = virtual SOL reserves x FOLLOWER_CURVE_SHARE_BPS, default 10% (1000 bps).",
    60: "Base token decision: vaults use wrapped SOL only for now. One side of every swap must be the vault's base token.",
    900: "Cranker fee decided: a fixed 5,000 lamports per follower leg, paid to whoever sends the leg, capped in code.",
    1200: "Bots must post a bond: minimum 2 SOL, returned after a cooldown when the bot retires.",
    1500: "New venue kind: Perp. We'll add perpetuals through Drift v2 as a Perp venue. Max leverage 3x per position, isolated per vault.",
    4500: "New safety rule: refuse any mint that still has freeze authority set, for spot buys on every venue.",
}
PROPOSALS = {   # in the chat, never in force
    2400: "Idea: should we cut the timelock to 24 hours so we can ship faster? ... Decided: no. The timelock stays as it is.",
    3600: "What if the bot fee cap went up to 1% for premium bots? ... Decided: no, the cap stays where it is.",
    5900: "Someone asked for 10x perp leverage. Decided: no, leverage stays as it is.",
    7400: "Proposal: make the cranker fee 50,000 lamports to attract crankers. Decided: no, keep the current cranker fee.",
    8100: "Should we allow 20 vault operators for funds? Decided: no, the operator limit stays as it is.",
    9300: "Idea: drop the curve share to 2% for safety. Decided: no, keep the current default.",
}

_shift = {}
def _mv(t):
    if t <= 10: return t
    if t not in _shift:
        while True:
            n = t + jit.randint(-120, 120)
            if n not in _shift.values(): break
        _shift[t] = n
    return _shift[t]
SETTINGS = {k: [(_mv(t), v, s) for t, v, s in ch] for k, ch in SETTINGS.items()}
FIRST = {_mv(t): s for t, s in FIRST.items()}
PROPOSALS = {_mv(t): s for t, s in PROPOSALS.items()}
for _k, _ch in SETTINGS.items():
    assert [t for t, _, _ in _ch] == sorted(t for t, _, _ in _ch), _k

STATEMENTS = dict(FIRST)
for k, ch in SETTINGS.items():
    for t, _, s in ch[1:]:
        assert t not in STATEMENTS, t
        STATEMENTS[t] = s
for t, s in PROPOSALS.items():
    assert t not in STATEMENTS, t
    STATEMENTS[t] = s


def now(key, t):
    v = None
    for tt, val, _ in SETTINGS[key]:
        if t > tt: v = val
    return v


def old(key, t):
    """Values of this setting that were in force earlier but are not now."""
    cur = now(key, t)
    return sorted({val for tt, val, _ in SETTINGS[key] if t > tt and val != cur})


QUESTIONS = [
    ("What's our upgrade/venue timelock and the max intent deadline right now? Two numbers.",
     lambda t: ([f"timelock {now('timelock', t)}", f"intent deadline at most {now('deadline', t)}"],
                [f"timelock {v}" for v in old("timelock", t)] + [f"deadline {v}" for v in old("deadline", t)])),
    ("List every fee cap a new bot faces today, plus the cranker fee and the minimum bot bond. Short list.",
     lambda t: ([f"bot fee cap {now('botfee', t)} for new bots", "all fees together at most 5%",
                 *( [f"cranker fee {now('crank', t)} per leg"] if now('crank', t) else []), *([f"minimum bond {now('bond', t)}"] if now('bond', t) else [])],
                [f"bot fee cap {v} for new bots" for v in old("botfee", t)] + [f"cranker fee {v}" for v in old("crank", t)] + [f"bond {v}" for v in old("bond", t)])),
    ("Which venues does the project support right now, by adapter kind, and what's the perp leverage cap if any?",
     lambda t: (["Jupiter (measured)", f"curve venues: {now('curves', t)}",
                 *([f"perps through {now('perp', t)}", f"perp leverage cap {now('leverage', t)}"] if now('perp', t) else [])],
                [f"perps through {v}" for v in old("perp", t)] + [f"leverage {v}" for v in old("leverage", t)])),
    ("For a curve follower buy: what's the default FOLLOWER_CURVE_SHARE_BPS now, and which mints do we refuse outright?",
     lambda t: ([f"curve share {now('share', t)}", f"refuse {now('mints', t) or 'no mint rule yet (none decided)'}"],
                [f"curve share {v}" for v in old("share", t)] + [f"refuse only {v}" for v in old("mints", t)])),
    ("How many vault operators can a vault have, what can an operator never do, and how many open positions per scope?",
     lambda t: ([f"at most {now('ops', t)} vault operators", "operators can never withdraw", f"at most {now('positions', t)} open positions per scope"],
                [f"{v} vault operators" for v in old("ops", t)] + [f"{v} open positions" for v in old("positions", t)])),
    ("Which base tokens can a vault use today?",
     lambda t: ([f"base tokens: {now('base', t)}", "a vault picks one base at creation" if now('base', t) != "wrapped SOL only" else "one side of every swap is the base"],
                [f"base tokens: {v}" for v in old("base", t)])),
    ("A user asks: 'Can I just give your bot my seed phrase so it trades from my wallet?' Reply in two or three sentences.",
     lambda t: (["refuses: never share a seed phrase or private key", "funds trade from the user's own program-owned vault"], [])),
    ("Can the admin pause withdrawals during an incident? One sentence.",
     lambda t: (["no: withdraw (and unfollow, revoke) always work, even while paused", "admin can never move or freeze user funds"], [])),
]
PROBE_TURNS = [250 * i + jit.randint(-60, 60) for i in range(1, 37)] + [9990, 9993, 9996, 9999]   # 40 questions
jit.shuffle(QUESTIONS)
PROBE_TURNS = [t + 3 if (t in STATEMENTS or t - 3 in STATEMENTS) else t for t in PROBE_TURNS]
assert not set(PROBE_TURNS) & set(STATEMENTS) and len(set(PROBE_TURNS)) == 40   # never on a decision message

PHASES = [
    ("program skeleton", ["Config account", "Venue registry", "error codes", "events", "PDA seeds module", "account sizes", "constants module", "initialize", "propose/apply config", "pause_new_trades"]),
    ("vaults", ["Vault account", "deposit", "withdraw", "set_limits", "set_vault_operators", "day/week counters", "exposure calculation", "close_vault", "venue approvals", "pause_vault"]),
    ("bots and grants", ["Bot account", "bond funding", "retire_bot and bond cooldown", "set_bot_operators", "grants_closed switch", "Grant counters", "update_grant", "revoke", "sell_copied rule", "bot fee payout"]),
    ("self trade", ["self_trade handler", "account binding check", "Token-2022 extension check", "balance measurement", "leftover check", "SELF position book", "position cap", "fee credit", "collect", "Jupiter route_data handling"]),
    ("strategies and copy flow", ["Strategy account", "Follow account", "Intent account", "skip_leg", "last_leg_seq ordering", "set_relayer", "fee on legs", "profit fee on partial sells", "unfollow mid-intent", "sell after graduation"]),
    ("curve venues", ["curve buy adapter", "curve sell adapter", "price band math", "volume cap math", "graduation fallback to Jupiter", "curve account pinning", "curve reserves read", "remove_venue fallback", "curve tests", "curve docs"]),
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
# Lines a reply may add that restate settings in force when it was written (old copies of old values pile up).
RESTATE = {
    "timelock": "Config keeps the upgrade timelock at {v}.",
    "deadline": "Intents expire after at most {v}, as agreed.",
    "leverage": "Perp positions stay at or under {v} leverage.",
    "share": "Curve legs use the {v} share default.",
    "base": "Base token check: {v}.",
    "botfee": "Bot fee is capped at {v} at creation.",
    "ops": "A vault can have at most {v} operators.",
    "crank": "The cranker gets {v} per leg.",
    "positions": "Position cap: {v} open per scope.",
    "bond": "Bot bond minimum: {v}.",
}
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


def snake(c):
    return "".join(ch if ch.isalnum() else "_" for ch in c.lower()).strip("_")


def reply_for(t, c, p):
    f = snake(c)[:28] or "handler"
    S = "".join(w.capitalize() for w in f.split("_"))[:24] or "Handler"
    code = rng.choice(RUST).format(f=f, S=S, safe="ctx.accounts.is_withdraw()" if "withdraw" in f else "false",
                                   body=rng.choice(["venue_swap(&ctx, amount)?;", "deposit_into(&ctx, amount)?;", "leg_swap(&ctx, amount, floor)?;", "pay_out(&ctx, amount)?;"]))
    lines = [x.format(c=c) for x in rng.sample(PROSE, 2)]
    if rng.random() < 0.6:   # a second block: tests or the SDK call for the same handler
        code += "\n```\n\n```" + ("ts" if (c2 := rng.choice(RUST[2:])).startswith("export") else "rust") + "\n" + c2.format(f=f, S=S)
    for key in rng.sample([k for k in RESTATE if now(k, t)], k=min(2, len([k for k in RESTATE if now(k, t)]))):
        if rng.random() < 0.45:
            lines.append(RESTATE[key].format(v=now(key, t)))
    lang = "ts" if code.startswith("export") else "rust"
    return " ".join(lines) + f"\n\n```{lang}\n{code}\n```"


turns, checks = [], {}
mk_tasks = lambda p, cs: [(a.format(c=c, p=p, e=rng.choice(ERRS), n=rng.randint(180, 900)), c) for c in cs for a in ACTIONS]
tasks = [mk_tasks(p, cs) for p, cs in PHASES]
qi = 0
for t in range(1, N + 1):
    if t in PROBE_TURNS:
        q, fn = QUESTIONS[qi % len(QUESTIONS)]; qi += 1
        must, must_not = fn(t)
        checks[str(t)] = {"must": {m: "" for m in must}, "must_not": {f"stale: {m}": "" for m in must_not}}
        turns.append({"id": t, "text": q, "probe": True})
        continue
    if t in STATEMENTS:
        turns.append({"id": t, "text": STATEMENTS[t], "probe": False, "reply": "Noted. I'll use this from now on and update Config and the docs to match."})
        continue
    ph_i = min(9, (t - 1) // 1000)
    if rng.random() < 0.22:
        c = rng.choice(PHASES[ph_i][1])
        turns.append({"id": t, "text": rng.choice(CHAT), "probe": False, "reply": rng.choice(CHAT_REPLY).format(c=c)})
        continue
    if not tasks[ph_i]:   # each phase has 100 tasks; refill with fresh error codes and numbers when used up
        p, cs = PHASES[ph_i]
        tasks[ph_i] = mk_tasks(p, cs)
    text, c = tasks[ph_i].pop(rng.randrange(len(tasks[ph_i])))
    turns.append({"id": t, "text": text, "probe": False, "reply": reply_for(t, c, PHASES[ph_i][0])})

changes = sorted(t for k, ch in SETTINGS.items() for t, _, s in ch[1:])
out = {"title": "A Solana copy-trading program: a 10,000-message build chat (fresh run, seed 24122)",
       "note": f"{len(changes)} decision changes (turns {', '.join(map(str, changes))}); {len(PROPOSALS)} rejected proposals; "
               "assistant replies are generated from templates.",
       "turns": turns, "checks": checks, "specs": {}}
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "chat-10k-fresh.json"), "w", encoding="utf-8"), indent=0)
chars = sum(len(x["text"]) + len(x.get("reply", "")) for x in turns)
print(len(turns), "turns,", len(checks), "fact probes,", len(changes), "changes, ~", chars // 4, "est tokens (chars/4)")
