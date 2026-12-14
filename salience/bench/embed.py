"""Embedders for Tier 2 scoring and the vector baselines. Vectors are L2-normalised and cached
on disk (SQLite), so repeated texts across questions and reruns are embedded only once."""
from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
import urllib.request
from array import array


def _norm(v: list) -> list:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class DiskCache:
    def __init__(self, path: str):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS emb (k TEXT PRIMARY KEY, v BLOB)")

    def get_many(self, keys: list) -> dict:
        out = {}
        for i in range(0, len(keys), 500):
            part = keys[i:i + 500]
            q = "SELECT k, v FROM emb WHERE k IN (%s)" % ",".join("?" * len(part))
            for k, v in self.db.execute(q, part):
                out[k] = list(array("f", v))
        return out

    def put_many(self, rows: dict) -> None:
        self.db.executemany("INSERT OR REPLACE INTO emb VALUES (?, ?)", [(k, array("f", v).tobytes()) for k, v in rows.items()])
        self.db.commit()


class OllamaEmbedder:
    """Local embeddings through Ollama's HTTP API (POST /api/embed). For nomic-embed-text the
    task prefixes 'search_query: ' and 'search_document: ' are added, as its model card asks."""

    def __init__(self, model: str = "nomic-embed-text", host: str = "http://127.0.0.1:11434",
                 cache_path: str = "data/cache/embeddings.sqlite", batch: int = 64):
        self.model, self.host, self.batch = model, host.rstrip("/"), batch
        self.cache = DiskCache(cache_path)
        self.nomic = "nomic" in model
        self.calls = 0

    def _key(self, text: str) -> str:
        return hashlib.sha1((self.model + "\x00" + text).encode("utf-8")).hexdigest()

    def _embed_raw(self, texts: list) -> list:
        body = json.dumps({"model": self.model, "input": texts, "truncate": True}).encode()
        req = urllib.request.Request(self.host + "/api/embed", data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            data = json.loads(r.read())
        self.calls += 1
        return [_norm(v) for v in data["embeddings"]]

    def _embed(self, texts: list) -> list:
        keys = [self._key(t) for t in texts]
        have = self.cache.get_many(list(set(keys)))
        missing = [(k, t) for k, t in dict(zip(keys, texts)).items() if k not in have]
        for i in range(0, len(missing), self.batch):
            part = missing[i:i + self.batch]
            vecs = self._embed_raw([t for _, t in part])
            new = {k: v for (k, _), v in zip(part, vecs)}
            self.cache.put_many(new)
            have.update(new)
        return [have[k] for k in keys]

    def embed_query(self, text: str) -> list:
        return self._embed([("search_query: " if self.nomic else "") + text])[0]

    def embed_documents(self, texts: list) -> list:
        return self._embed([("search_document: " if self.nomic else "") + t for t in texts])
