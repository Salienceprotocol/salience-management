"""LongMemEval loader (Track A). Dataset: xiaowu0162/longmemeval-cleaned (MIT on its dataset card;
confirm in the legal checklist). Not redistributed: download into data/ yourself.

Each question has ~50 past chat sessions (the "haystack"), each a list of turns with a
`has_answer` label on the turns that hold the answer. Every turn becomes an Item
(long turns are split into chunks); evidence = items cut from has_answer turns."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime

from ..score import Item
from ..text import est_tokens, split_chunks

DATE_FMT = "%Y/%m/%d (%a) %H:%M"


def parse_date(s: str) -> float:
    try:
        return datetime.strptime(s.strip(), DATE_FMT).timestamp()
    except (ValueError, AttributeError, OSError):
        return 0.0


@dataclass
class Question:
    id: str
    type: str
    question: str
    answer: str
    date: str
    ts: float
    abstention: bool
    items: list
    evidence_ids: set
    answer_sessions: list
    session_dates: dict = field(default_factory=dict)

    @property
    def total_tokens(self) -> int:
        return sum(i.tokens for i in self.items)


def split_of(qid: str, test_share: int = 5) -> str:
    """Fixed dev/test split by hash of the question id (1 in `test_share` goes to test)."""
    return "test" if int(hashlib.sha256(qid.encode()).hexdigest(), 16) % test_share == 0 else "dev"


def load(path: str, chunk_tokens: int = 350) -> list:
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    out = []
    for q in raw:
        items, evidence, turn_no = [], set(), 0
        dates = {}
        for si, (sid, sdate, sess) in enumerate(zip(q["haystack_session_ids"], q["haystack_dates"], q["haystack_sessions"])):
            ts = parse_date(sdate)
            dates[sid] = sdate
            for ti, turn in enumerate(sess):
                text = str(turn.get("content", ""))
                if not text.strip():
                    continue
                chunks = split_chunks(text, chunk_tokens)
                for c, chunk in enumerate(chunks):
                    iid = f"{sid}:{ti}" + (f"#{c + 1}" if len(chunks) > 1 else "")
                    it = Item(id=iid, text=chunk, role=turn.get("role", "user"), turn=turn_no, ts=ts,
                              tokens=est_tokens(chunk), meta={"session": sid, "date": sdate, "has_answer": bool(turn.get("has_answer"))})
                    items.append(it)
                    if turn.get("has_answer"):
                        evidence.add(iid)
                turn_no += 1
        out.append(Question(
            id=q["question_id"], type=q["question_type"], question=q["question"], answer=str(q["answer"]),
            date=q["question_date"], ts=parse_date(q["question_date"]), abstention=q["question_id"].endswith("_abs"),
            items=items, evidence_ids=evidence, answer_sessions=list(q.get("answer_session_ids") or []), session_dates=dates))
    return out


def dataset_fingerprint(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:16]
