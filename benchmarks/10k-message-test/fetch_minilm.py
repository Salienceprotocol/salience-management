"""Download all-MiniLM-L6-v2 (quantized ONNX, Apache-2.0) from Hugging Face into ./minilm, for --embed and --arm vector."""
import os, urllib.request

BASE = "https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/main/"
DST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "minilm")
for f in ["tokenizer.json", "onnx/model_quantized.onnx"]:
    p = os.path.join(DST, f)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if not os.path.exists(p):
        print("downloading", f)
        urllib.request.urlretrieve(BASE + f, p)
print("MiniLM ready in", DST)
