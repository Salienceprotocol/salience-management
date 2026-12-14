"""Copy the salience Python package files the browser app runs (in Pyodide) into
ui/chat-analyzer/py/, and write the file list the page loads. Run after changing the core."""
import json
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "ui", "chat-analyzer", "py")
FILES = ["__init__.py", "params.py", "bm25.py", "text.py", "features.py", "risk.py", "score.py", "select.py", "chats.py",
         "replay/__init__.py", "replay/loaders.py", "replay/run.py", "bench/__init__.py", "bench/strategies.py"]

shutil.rmtree(OUT, ignore_errors=True)
for f in FILES:
    dst = os.path.join(OUT, "salience", f)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, "salience", f), dst)
with open(os.path.join(OUT, "files.json"), "w") as fh:
    json.dump(["salience/" + f for f in FILES], fh)
print(len(FILES), "files ->", OUT)
