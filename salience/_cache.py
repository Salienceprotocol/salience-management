"""Memoised per-text work (0.2.2). Scoring a long history used to redo, on every select(), the parts that depend only
on an item's own text: its words, entities, word pairs, risk patterns and kind markers. These helpers compute them
once per distinct text and return immutable values, so results are exactly the same, only faster.

Internal: the public functions in text.py, features.py and risk.py are unchanged."""
from __future__ import annotations

from functools import lru_cache

from . import features as Fx
from .risk import content_risk
from .text import content_words, entities, shingles

_SIZE = 1 << 20          # distinct texts kept (about a million message chunks)


@lru_cache(maxsize=_SIZE)
def words_set(text: str) -> frozenset:
    return frozenset(content_words(text))


@lru_cache(maxsize=_SIZE)
def term_counts(text: str) -> tuple:
    """(counts dict, total) of stemmed content words; the dict must not be changed by callers."""
    counts: dict = {}
    for w in content_words(text):
        counts[w] = counts.get(w, 0) + 1
    return counts, sum(counts.values())


@lru_cache(maxsize=_SIZE)
def entity_set(text: str) -> frozenset:
    return frozenset(entities(text))


@lru_cache(maxsize=_SIZE)
def pairs(text: str) -> frozenset:
    return frozenset(shingles(text))


@lru_cache(maxsize=_SIZE)
def risk(text: str, role: str) -> tuple:
    r, reasons = content_risk(text, role)
    return r, tuple(reasons)


@lru_cache(maxsize=_SIZE)
def importance(kind: str, text: str) -> tuple:
    return Fx.importance(kind, text)


@lru_cache(maxsize=_SIZE)
def actionability(kind: str, text: str) -> tuple:
    return Fx.actionability(kind, text)


def clear() -> None:
    for f in (words_set, term_counts, entity_set, pairs, risk, importance, actionability):
        f.cache_clear()
