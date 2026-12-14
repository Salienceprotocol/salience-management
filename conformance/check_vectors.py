"""Check an implementation against the conformance vectors (default: this Python SDK).

    python conformance/check_vectors.py [conformance/vectors-0.2.1.json]

Exit code 0 when every case conforms."""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from salience import params as P  # noqa: E402
from make_vectors import run_case  # noqa: E402


def compare(exp, got, tol, where, errs):
    if isinstance(exp, bool) or exp is None or isinstance(exp, str):
        if exp != got:
            errs.append(f"{where}: expected {exp!r}, got {got!r}")
    elif isinstance(exp, (int, float)):
        if not isinstance(got, (int, float)) or abs(exp - got) > tol + 1e-12:
            errs.append(f"{where}: expected {exp}, got {got}")
    elif isinstance(exp, list):
        if not isinstance(got, list) or len(exp) != len(got):
            errs.append(f"{where}: expected {exp!r}, got {got!r}")
        else:
            for i, (a, b) in enumerate(zip(exp, got)):
                compare(a, b, tol, f"{where}[{i}]", errs)
    elif isinstance(exp, dict):
        if not isinstance(got, dict) or set(exp) != set(got):
            errs.append(f"{where}: keys {sorted(exp)} vs {sorted(got) if isinstance(got, dict) else got!r}")
        else:
            for k in exp:
                compare(exp[k], got[k], tol, f"{where}.{k}", errs)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    path = argv[0] if argv else os.path.join(HERE, f"vectors-{P.FORMULA_VERSION}.json")
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    errs = []
    if doc["formula"] != P.FORMULA_VERSION:
        errs.append(f"formula: vectors {doc['formula']} vs implementation {P.FORMULA_VERSION}")
    if doc["params_blob"] != P.params_blob():
        errs.append("params_blob differs")
    if doc["params_hash"] != P.params_hash():
        errs.append(f"params_hash: {doc['params_hash']} vs {P.params_hash()}")
    for case in doc["cases"]:
        compare(case["expected"], run_case(case["input"]), doc["tolerance"], case["name"], errs)
    for e in errs[:30]:
        print("FAIL", e)
    print(f"{len(doc['cases'])} cases, {len(errs)} mismatches ({os.path.basename(path)})")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
