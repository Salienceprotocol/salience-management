"""0.2.2 speed-ups give the same results as the plain computations they replace."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from salience import Salience  # noqa: E402
from salience import params as P  # noqa: E402
from salience.score import Item, Scored, score_items  # noqa: E402
from salience.select import select  # noqa: E402
from salience.text import jaccard, shingles  # noqa: E402

WORDS = ("deploy vault fee cap timelock postgres port retry curve share bond operator leg crank docs audit "
         "friday never always change from to now is the a of").split()


def brute_select(scored, budget):
    """The 0.2.1 greedy loop: every round checks every item."""
    cfg = P.SELECTION
    lam, beta, min_s, max_r, floor = cfg["redundancy_lambda"], cfg["density_exponent"], 0.0, cfg["max_risk"], cfg["min_tokens_for_density"]
    pool = [s for s in scored if s.risk < max_r and not s.duplicate_of and s.salience >= min_s]
    chosen, used = [], 0
    sh = {id(s): shingles(s.item.text) for s in pool}
    ov = {id(s): 0.0 for s in pool}
    while pool:
        best, bs = None, -1.0
        for s in pool:
            if used + s.tokens > budget:
                continue
            adj = s.salience * (1.0 - lam * ov[id(s)])
            if adj < min_s:
                continue
            sc = adj / (max(s.tokens, floor) ** beta)
            if sc > bs:
                best, bs = s, sc
        if best is None:
            break
        chosen.append(best)
        used += best.tokens
        pool.remove(best)
        for s in pool:
            j = jaccard(sh[id(s)], sh[id(best)])
            if j > ov[id(s)]:
                ov[id(s)] = j
    return [s.item.id for s in chosen], used


def text(rng, n):
    return " ".join(rng.choice(WORDS) for _ in range(n))


class LazySelect(unittest.TestCase):
    def test_same_picks_as_the_plain_loop(self):
        for seed in range(40):
            rng = random.Random(seed)
            items = [Item(id=f"i{k}", text=text(rng, rng.randint(2, 40)), role=rng.choice(["user", "assistant"]), turn=k)
                     for k in range(rng.randint(5, 120))]
            scored = score_items(items, text(rng, 6), now_turn=len(items))
            if seed % 3 == 0:                    # ties: equal salience and size
                for s in scored[::4]:
                    s.salience = 0.5
            budget = rng.randint(10, 600)
            sel = select(scored, budget)
            ids, used = brute_select(scored, budget)
            self.assertEqual(sorted(sel.kept_ids()), sorted(ids), f"seed {seed}")
            self.assertEqual(sel.tokens, used)


class IncrementalNovelty(unittest.TestCase):
    def test_memory_select_matches_scoring_from_scratch(self):
        rng = random.Random(5)
        for n in (30, 700, 2500):            # below 640 the limit is 64; above, it grows with the position
            mem = Salience(budget_tokens=300)
            base = [text(rng, rng.randint(3, 30)) for _ in range(40)]
            for k in range(n):
                mem.write(rng.choice(base) if rng.random() < 0.3 else text(rng, rng.randint(3, 30)), role=rng.choice(["user", "assistant"]))
            task = "what is the fee cap now"
            fast = mem.select(task)
            ref = score_items([Item(id=i.id, text=i.text, role=i.role, turn=i.turn) for i in mem.items], task, now_turn=n)
            fs = {s.item.id: s for s in mem._last.values()}
            for s in ref:
                self.assertEqual((s.salience, s.duplicate_of, s.factors["novelty"]), (fs[s.item.id].salience, fs[s.item.id].duplicate_of, fs[s.item.id].factors["novelty"]))
            self.assertEqual(fast.kept_ids(), select(ref, 300, pin_last=4).kept_ids())

    def test_wrong_length_novelty_is_refused(self):
        items = [Item(id="a", text="one two three"), Item(id="b", text="four five six")]
        with self.assertRaises(ValueError):
            score_items(items, "x", novelty=[(0.0, None)])


if __name__ == "__main__":
    unittest.main()
