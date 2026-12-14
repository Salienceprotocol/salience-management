import json
import os
import tempfile
import unittest

from salience.bench import longmemeval as L
from salience.bench import metrics as M
from salience.bench import qa as Q
from salience.bench import strategies as S


def _fake_dataset(path):
    filler = "We talked about the weather and some movies we liked this week. " * 3
    data = [{
        "question_id": "q1", "question_type": "single-session-user",
        "question": "What breed is my dog Biscuit?", "answer": "golden retriever",
        "question_date": "2023/05/20 (Sat) 10:00",
        "haystack_dates": ["2023/05/01 (Mon) 09:00", "2023/05/10 (Wed) 09:00", "2023/05/19 (Fri) 09:00"],
        "haystack_session_ids": ["s1", "ans_s2", "s3"],
        "haystack_sessions": [
            [{"role": "user", "content": filler}, {"role": "assistant", "content": filler}],
            [{"role": "user", "content": "My dog Biscuit is a golden retriever, two years old.", "has_answer": True},
             {"role": "assistant", "content": "Golden retrievers are lovely dogs!"}],
            [{"role": "user", "content": filler + " cooking pasta"}, {"role": "assistant", "content": filler + " recipes"}],
        ],
        "answer_session_ids": ["ans_s2"],
    }, {
        "question_id": "q2_abs", "question_type": "single-session-user", "question": "What is my cat's name?",
        "answer": "You never mentioned a cat.", "question_date": "2023/05/20 (Sat) 10:00",
        "haystack_dates": ["2023/05/01 (Mon) 09:00"], "haystack_session_ids": ["s1"],
        "haystack_sessions": [[{"role": "user", "content": filler}]], "answer_session_ids": [],
    }]
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh)


class BenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.path = os.path.join(cls.dir, "lme.json")
        _fake_dataset(cls.path)
        cls.qs = L.load(cls.path)

    def test_loader(self):
        q, a = self.qs
        self.assertEqual(len(q.items), 6)
        self.assertEqual(q.evidence_ids, {"ans_s2:0"})
        self.assertFalse(q.abstention)
        self.assertTrue(a.abstention)
        self.assertGreater(q.ts, q.items[0].ts)

    def test_bm25_ranks_match_first(self):
        q = self.qs[0]
        sc = S.BM25([it.text for it in q.items]).scores(q.question)
        self.assertEqual(q.items[sc.index(max(sc))].id, "ans_s2:0")

    def test_strategies_respect_budget_and_find_evidence(self):
        q, ctx = self.qs[0], S.Context()
        for name in ("recent", "bm25", "salience_t1", "salience_t1_fill"):
            kept = S.STRATEGIES[name](q, 40, ctx)
            self.assertLessEqual(sum(it.tokens for it in kept), 40, name)
        for name in ("bm25", "salience_t1", "salience_t1_fill"):
            r = M.record(q, name, 40, S.STRATEGIES[name](q, 40, ctx))
            self.assertEqual(r["turn_recall"], 1.0, name)
        r = M.record(q, "recent", 40, S.STRATEGIES["recent"](q, 40, ctx))
        self.assertEqual(r["turn_recall"], 0.0)

    def test_summary_and_report(self):
        q, ctx = self.qs[0], S.Context()
        rows = [M.record(q, n, 40, S.STRATEGIES[n](q, 40, ctx)) for n in ("recent", "salience_t1")]
        summ = M.summarize(rows, iters=50)
        self.assertEqual(len(summ["table"]), 2)
        self.assertIn("Paired differences", M.render_markdown(summ, {"x": 1}))

    def test_qa_helpers(self):
        q, ctx = self.qs[0], S.Context()
        prompt = Q.build_prompt(q, S.STRATEGIES["bm25"](q, 40, ctx))
        self.assertIn("golden retriever", prompt)
        self.assertIn("Session on 2023/05/10", prompt)
        self.assertEqual(Q.contains_answer("It's a Golden Retriever.", "golden retriever"), 1.0)
        self.assertEqual(Q.contains_answer("A poodle.", "golden retriever"), 0.0)

    def test_split_is_stable(self):
        self.assertEqual(L.split_of("gpt4_2655b836"), L.split_of("gpt4_2655b836"))


class TestFollowups(unittest.TestCase):
    def test_classifier(self):
        from salience.bench.followups import is_followup
        for t in ["ok", "?", "go ahead with 3\u20136", "fix that", "yes do it", "why?"]:
            self.assertTrue(is_followup(t), t)
        for t in ["Build a website for developers", "what is the price of BTC", "<ide_opened_file>x</ide_opened_file>"]:
            self.assertFalse(is_followup(t), t)

    def test_pinned_salience_keeps_previous_reply(self):
        from salience.bench.followups import evaluate
        msgs = [("user", f"Notes about lunch menus and parking spaces number {k}.", None) for k in range(40)]
        msgs += [("assistant", "Findings: 1 vault drain, 2 LP fee cap, 3 gateway peer lock, 4 burn window, 5 DVN, 6 docs.", None),
                 ("user", "go ahead with 3-6", None), ("assistant", "Fixed gateway peer lock, burn window, DVN and docs.", None)]
        row = evaluate({"id": "c", "title": "t", "messages": msgs}, 41, 40, budget=200)
        self.assertEqual(row["prev_kept"]["salience_pin"], 1.0)
        self.assertEqual(row["prev_kept"]["recent"], 1.0)


if __name__ == "__main__":
    unittest.main()
