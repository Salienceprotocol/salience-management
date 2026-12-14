"""Pre-release scan: does anything we would publish contain personal or secret data?

Scans the files that would be published:
  - in a git repository: tracked files plus untracked files that are not ignored;
  - otherwise: every file under the project root that .gitignore does not exclude;
  - plus the contents of built distributions (wheels and sdists) in dist/ or given with --dist.

It looks for:
  - personal paths: drive-letter user folders (C:\\Users\\name), /Users/name, /home/name
  - e-mail addresses (example domains such as example.com / .test / .invalid are allowed)
  - private keys and API keys / tokens (PEM blocks, provider key formats, hex keys assigned to a "key" name)
  - private words: a comma-separated denylist in the environment variable SALIENCE_PRIVATE_WORDS
    (case-insensitive), so the names themselves never have to be written into the repository.

    SALIENCE_PRIVATE_WORDS="word1,word2" python scripts/release_check.py [--root .] [--dist dist/x.whl ...]

Exit code 1 when anything is found, 0 when clean, 2 on usage errors.
"""
from __future__ import annotations

import argparse
import fnmatch
import glob
import io
import os
import re
import subprocess
import sys
import tarfile
import zipfile

ALLOWED_EMAIL_DOMAINS = ("example.com", "example.org", "example.net", "example.test", "example.invalid", "y.z")
ALLOWED_EMAIL_SUFFIXES = (".example", ".test", ".invalid", ".localhost", ".example.com")
ALLOWED_EMAILS = ("noreply@anthropic.com",)      # commit attribution trailer, not personal

_PEM = "-----" + "BEGIN" + r" [A-Z ]*PRIVATE KEY" + "-----"
CHECKS = [
    ("personal path", re.compile(r"\b[A-Za-z]:[\\/]{1,2}Users[\\/]{1,2}(?!<|\{|%|\$|Public\b|Default\b|you\b|name\b|username\b)[^\\/\s\"'`<>]+", re.I)),
    ("personal path", re.compile(r"(?<![\w.])/(?:Users|home)/(?!<|\{|\$|you\b|name\b|username\b|runner\b|user\b|pyodide\b)[A-Za-z0-9._-]+")),
    ("email address", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b")),
    ("private key", re.compile(_PEM)),
    ("api key", re.compile(r"\b(?:sk-ant-[A-Za-z0-9_-]{20,}|sk-(?:proj-)?[A-Za-z0-9]{32,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{36}"
                           r"|github_pat_[A-Za-z0-9_]{40,}|xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}|hf_[A-Za-z0-9]{30,})\b")),
    ("hex private key", re.compile(r"(?i)\b(?:private[_ ]?key|priv[_ ]?key|secret|mnemonic)\b\s*[:=]\s*['\"]?(?:0x)?[0-9a-f]{64}\b")),
]


def private_words() -> list:
    raw = os.environ.get("SALIENCE_PRIVATE_WORDS", "")
    return [w.strip().lower() for w in raw.split(",") if w.strip()]


def email_allowed(m: str) -> bool:
    m = m.lower()
    dom = m.split("@", 1)[1]
    return m in ALLOWED_EMAILS or dom in ALLOWED_EMAIL_DOMAINS or dom.endswith(ALLOWED_EMAIL_SUFFIXES)


def scan_text(name: str, text: str, words: list) -> list:
    hits = []
    for n, line in enumerate(text.splitlines(), 1):
        for kind, rx in CHECKS:
            for m in rx.finditer(line):
                if kind == "email address" and email_allowed(m.group(0)):
                    continue
                hits.append((name, n, kind, m.group(0)))
        low = line.lower()
        for w in words:
            if w in low:
                hits.append((name, n, "private word", w))
    return hits


def decode(data: bytes):
    if b"\x00" in data[:8192]:
        return None                                   # binary
    return data.decode("utf-8", errors="replace")


# ---------- which files would be published ----------

def _gitignore_rules(root: str) -> list:
    rules = []
    path = os.path.join(root, ".gitignore")
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#"):
                    rules.append(line)
    return rules


def _ignored(rel: str, is_dir: bool, rules: list) -> bool:
    """Minimal .gitignore semantics: 'name/' matches directories, globs match a path or its basename,
    a leading '/' anchors to the root, '!' re-includes."""
    base = rel.rsplit("/", 1)[-1]
    out = False
    for r in rules:
        neg = r.startswith("!")
        pat = r[1:] if neg else r
        dir_only = pat.endswith("/")
        pat = pat.rstrip("/")
        if dir_only and not is_dir:
            continue
        anchored = pat.startswith("/") or "/" in pat
        pat = pat.lstrip("/")
        hit = fnmatch.fnmatch(rel, pat) if anchored else fnmatch.fnmatch(base, pat)
        if hit:
            out = not neg
    return out


def published_files(root: str) -> list:
    try:
        r = subprocess.run(["git", "-C", root, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        if r.returncode == 0:
            files = subprocess.run(["git", "-C", root, "ls-files", "--cached", "--others", "--exclude-standard"],
                                   capture_output=True, text=True, check=True).stdout.splitlines()
            return sorted(set(files))
    except (OSError, subprocess.CalledProcessError):
        pass
    rules = _gitignore_rules(root)
    out = []
    for d, dirs, files in os.walk(root):
        rel_d = os.path.relpath(d, root).replace("\\", "/")
        rel_d = "" if rel_d == "." else rel_d + "/"
        dirs[:] = [x for x in dirs if x != ".git" and not _ignored(rel_d + x, True, rules)]
        out += [rel_d + f for f in files if not _ignored(rel_d + f, False, rules)]
    return sorted(out)


def archive_members(path: str):
    if path.endswith(".whl") or path.endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                if not n.endswith("/"):
                    yield n, z.read(n)
    elif path.endswith((".tar.gz", ".tgz", ".tar")):
        with tarfile.open(path) as t:
            for m in t.getmembers():
                if m.isfile():
                    yield m.name, t.extractfile(m).read()


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--dist", nargs="*", default=None, help="wheel / sdist files to scan (default: dist/* under root)")
    ap.add_argument("--list", action="store_true", help="print every scanned file")
    a = ap.parse_args(argv)
    words = private_words()
    if not words:
        print("note: SALIENCE_PRIVATE_WORDS is empty; only generic checks run", file=sys.stderr)
    hits, n_files = [], 0
    for rel in published_files(a.root):
        with open(os.path.join(a.root, rel), "rb") as fh:
            text = decode(fh.read())
        n_files += 1
        if a.list:
            print("  scan", rel)
        if text is not None:
            hits += scan_text(rel, text, words)
        hits += [(rel, 0, "private word in file name", w) for w in words if w in rel.lower()]
    dists = a.dist if a.dist is not None else sorted(glob.glob(os.path.join(a.root, "dist", "*")))
    for d in dists:
        for name, data in archive_members(d):
            n_files += 1
            label = f"{os.path.basename(d)}!{name}"
            if a.list:
                print("  scan", label)
            text = decode(data)
            if text is not None:
                hits += scan_text(label, text, words)
            hits += [(label, 0, "private word in file name", w) for w in words if w in name.lower()]
    for name, line, kind, what in hits:
        shown = what if kind in ("private word", "private word in file name") else (what[:6] + "…" if len(what) > 6 else what)
        print(f"{name}:{line}: {kind}: {shown}")
    print(f"release check: {n_files} files scanned ({len(dists)} distributions), {len(hits)} findings")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
