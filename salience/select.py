"""Selection rule: the set of items with the most total salience that fits the token budget,
with a redundancy penalty. Greedy by salience density (a standard knapsack approximation).
Also holds the baselines used for comparison: full context and most-recent-first."""
from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from typing import Optional

from . import params as P
from .score import Scored
from . import _cache
from .text import jaccard, shingles


@dataclass
class Selection:
    kept: list                      # list[Scored], in original conversation order
    dropped: list                   # list[(Scored, reason)]
    tokens: int
    budget: int
    strategy: str
    meta: dict = field(default_factory=dict)

    def kept_ids(self) -> list:
        return [s.item.id for s in self.kept]


def _order_key(s: Scored):
    return (s.item.turn if s.item.turn is not None else 10 ** 9, s.item.ts or 0.0)


def select(scored: list, budget_tokens: int, *, redundancy_lambda: Optional[float] = None,
           density_exponent: Optional[float] = None, min_salience: Optional[float] = None,
           max_risk: Optional[float] = None, pin_last: int = 0, pin_share: float = 0.25) -> Selection:
    """pin_last: the newest N items are kept whatever their score (short follow-ups such as
    "go ahead with 3-6" refer to the latest reply), using at most pin_share of the budget;
    salience fills the rest. The first pinned item may use more than pin_share (but not more than the
    budget); items at or above max_risk are never pinned.

    Ties in the ranking go to the item that comes first in `scored`."""
    if (isinstance(budget_tokens, bool) or not isinstance(budget_tokens, (int, float)) or budget_tokens != budget_tokens
            or budget_tokens < 0 or budget_tokens == float("inf")):
        raise ValueError(f"budget_tokens must be a non-negative number of tokens, got {budget_tokens!r}")
    if isinstance(pin_last, bool) or not isinstance(pin_last, int) or pin_last < 0:
        raise ValueError(f"pin_last must be a non-negative integer, got {pin_last!r}")
    if not 0.0 <= pin_share <= 1.0:
        raise ValueError(f"pin_share must be in [0, 1], got {pin_share!r}")
    if pin_last > 0:
        mr = P.SELECTION["max_risk"] if max_risk is None else max_risk
        cap, pinned, ptok = int(budget_tokens * pin_share), [], 0
        for s in sorted(scored, key=_order_key, reverse=True)[:pin_last]:
            if s.risk >= mr or s.tokens > budget_tokens - ptok:
                continue
            if pinned and ptok + s.tokens > cap:
                break
            pinned.append(s)
            ptok += s.tokens
        ids = {id(s) for s in pinned}
        sub = select([s for s in scored if id(s) not in ids], max(0, budget_tokens - ptok),
                     redundancy_lambda=redundancy_lambda, density_exponent=density_exponent,
                     min_salience=min_salience, max_risk=max_risk)
        return Selection(kept=sorted(sub.kept + pinned, key=_order_key), dropped=sub.dropped, tokens=sub.tokens + ptok,
                         budget=budget_tokens, strategy="salience",
                         meta={**sub.meta, "pinned": [s.item.id for s in pinned]})
    cfg = P.SELECTION
    lam = cfg["redundancy_lambda"] if redundancy_lambda is None else redundancy_lambda
    beta = cfg["density_exponent"] if density_exponent is None else density_exponent
    # fill mode (default since 0.2.0) spends the budget: only risk and duplicates are excluded
    min_s = (0.0 if cfg.get("fill") else cfg["min_salience"]) if min_salience is None else min_salience
    max_r = cfg["max_risk"] if max_risk is None else max_risk
    floor = cfg["min_tokens_for_density"]

    dropped, pool = [], []
    for s in scored:
        if s.risk >= max_r:
            dropped.append((s, "blocked: " + (s.flags[0] if s.flags else f"risk {s.risk:.2f}")))
        elif s.duplicate_of:
            dropped.append((s, f"duplicate of {s.duplicate_of}"))
        elif s.salience < min_s:
            dropped.append((s, f"below minimum salience ({s.salience:.2f} < {min_s})"))
        else:
            pool.append(s)

    # Greedy: each round takes the item with the best adjusted density (ties: earliest in `scored`).
    # 0.2.2: lazy evaluation, same picks as checking every item every round. An item's score can only fall
    # (its overlap with the chosen items only grows) and an item that doesn't fit never fits later, so the
    # top of a heap of last-known scores, once brought up to date, is the true best.
    n = len(pool)
    sh = [_cache.pairs(s.item.text) for s in pool]
    dens = [max(s.tokens, floor) ** beta for s in pool]
    overlap = [0.0] * n                      # max overlap with the chosen items folded in so far
    folded = [0] * n                         # how many chosen items are folded into overlap[i]
    picked = [False] * n
    chosen, chosen_sh, used = [], [], 0

    def current(i):
        adj = pool[i].salience * (1.0 - lam * overlap[i])
        return adj, adj / dens[i]

    heap = [(-current(i)[1], i) for i in range(n)]
    heapq.heapify(heap)
    while heap:
        neg, i = heapq.heappop(heap)
        s = pool[i]
        if used + s.tokens > budget_tokens:
            continue                            # used only grows: it will never fit
        if folded[i] < len(chosen_sh):
            for c in chosen_sh[folded[i]:]:
                if c:
                    j = jaccard(sh[i], c)
                    if j > overlap[i]:
                        overlap[i] = j
            folded[i] = len(chosen_sh)
        adj, score = current(i)
        if adj < min_s:
            continue                            # not worth any tokens (now that similar items are in)
        if score != -neg:
            heapq.heappush(heap, (-score, i))   # it fell: put it back at its new place
            continue
        picked[i] = True
        chosen.append(s)
        chosen_sh.append(sh[i])
        used += s.tokens
    for i, s in enumerate(pool):
        if not picked[i]:
            dropped.append((s, "over budget" if used + s.tokens > budget_tokens else "redundant with selected items"))
    chosen.sort(key=_order_key)
    return Selection(kept=chosen, dropped=dropped, tokens=used, budget=budget_tokens, strategy="salience")


def recent(scored: list, budget_tokens: int) -> Selection:
    """Baseline: newest items first until the budget is full (what most chat apps do)."""
    kept, used = [], 0
    for s in sorted(scored, key=_order_key, reverse=True):
        if used + s.tokens > budget_tokens:
            break
        kept.append(s)
        used += s.tokens
    kept.sort(key=_order_key)
    ids = {id(s) for s in kept}
    return Selection(kept=kept, dropped=[(s, "older than the budget allows") for s in scored if id(s) not in ids],
                     tokens=used, budget=budget_tokens, strategy="recent")


def full(scored: list) -> Selection:
    """Baseline: send everything."""
    kept = sorted(scored, key=_order_key)
    return Selection(kept=kept, dropped=[], tokens=sum(s.tokens for s in kept), budget=0, strategy="full")
