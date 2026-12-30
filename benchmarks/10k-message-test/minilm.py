"""Meaning search for the 10K test: all-MiniLM-L6-v2 (quantized ONNX, the same model Salience Chat ships), mean pooled
and L2-normalised, so a dot product is cosine similarity. Vectors are cached on disk by text hash.
Needs: pip install onnxruntime "tokenizers<1" numpy, and the model files (python fetch_minilm.py puts them in ./minilm)."""
import atexit, hashlib, os, pickle
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

MODEL = os.environ.get("MINILM_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "minilm"))


class MiniLM:
    def __init__(self, cache_path, max_len=256, batch=32):
        if not os.path.exists(os.path.join(MODEL, "tokenizer.json")):
            raise SystemExit(f"MiniLM model not found in {MODEL}: run python fetch_minilm.py (or set MINILM_DIR)")
        self.tok = Tokenizer.from_file(os.path.join(MODEL, "tokenizer.json"))
        if not hasattr(self.tok, "enable_truncation"):
            raise SystemExit('tokenizers 1.x changed its API: pip install "tokenizers<1" (the test used 0.x)')
        self.tok.enable_truncation(max_len)
        self.tok.enable_padding()
        so = ort.SessionOptions(); so.intra_op_num_threads = os.cpu_count() or 4
        self.sess = ort.InferenceSession(os.path.join(MODEL, "onnx", "model_quantized.onnx"), so, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.sess.get_inputs()}
        self.batch, self.cache_path = batch, cache_path
        self.cache = pickle.load(open(cache_path, "rb")) if os.path.exists(cache_path) else {}
        self.new = self.unsaved = 0
        atexit.register(self.save)

    def _run(self, texts):
        enc = self.tok.encode_batch(texts)
        ids = np.array([e.ids for e in enc], dtype=np.int64)
        mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self.inputs:
            feed["token_type_ids"] = np.zeros_like(ids)
        h = self.sess.run(None, feed)[0]
        m = mask[..., None].astype(np.float32)
        v = (h * m).sum(1) / np.maximum(m.sum(1), 1e-9)
        return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12)

    def embed(self, texts):
        keys = [hashlib.sha1(t.encode("utf-8")).hexdigest() for t in texts]
        todo = [(k, t) for k, t in dict(zip(keys, texts)).items() if k not in self.cache]
        for i in range(0, len(todo), self.batch):
            part = todo[i:i + self.batch]
            for (k, _), v in zip(part, self._run([t for _, t in part])):
                self.cache[k] = [float(x) for x in v]
            self.new += len(part)
            self.unsaved += len(part)
        if self.unsaved >= 5000:          # the cache gets big at 100K messages: save in batches (and at exit)
            self.save()
        return [self.cache[k] for k in keys]

    def save(self):
        if self.unsaved:
            pickle.dump(self.cache, open(self.cache_path + ".tmp", "wb"), protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(self.cache_path + ".tmp", self.cache_path)
            self.unsaved = 0
