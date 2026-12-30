"""Embed every chunk of a chat once (MiniLM), so the vector and Salience-improved runs start from a full cache.
Usage: python pre_embed.py --script chat-100k.json --emb-cache minilm-cache-100k.pkl"""
import argparse, json, os, time
from common import HERE, split_chunks
from minilm import MiniLM

ap = argparse.ArgumentParser()
ap.add_argument("--script", default="chat-100k.json")
ap.add_argument("--emb-cache", default="minilm-cache-100k.pkl")
a = ap.parse_args()
script = json.load(open(os.path.join(HERE, a.script), encoding="utf-8"))
texts = list(dict.fromkeys(ch for t in script["turns"] if not t.get("probe")
                           for x in (t["text"], t["reply"]) for ch in split_chunks(x, 350)))
emb = MiniLM(os.path.join(HERE, "runs", a.emb_cache))
t0 = time.time()
for i in range(0, len(texts), 4096):
    emb.embed(texts[i:i + 4096])
    print(f"{min(i + 4096, len(texts)):,}/{len(texts):,} distinct chunks, {time.time() - t0:.0f}s", flush=True)
emb.save()
