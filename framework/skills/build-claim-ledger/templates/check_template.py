"""Checks of ledger claims against the authors' own code.

Copy to output/knowledge/checks/<name>.py and run from the repository root:
    python output/knowledge/checks/<name>.py > output/knowledge/checks/<name>_results.jsonl \
        2> output/knowledge/checks/<name>_err.txt

Each check prints one JSON line: {"check": id, "claims": [...], "pass": bool, "result": ...}.
Import the repo's functions; never copy or edit them.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]          # repository root
CODE = ROOT / "source" / "code"
sys.path.insert(0, str(CODE))

# from <package> import <function>                  # the authors' own code


def emit(check: str, claims: list[str], result: object, passed: bool) -> None:
    print(json.dumps({"check": check, "claims": claims, "pass": bool(passed), "result": result}, default=float), flush=True)


def check_example() -> None:
    """S1: <what the claim says, and how this tests it>."""
    value = 1.0                                       # compute with the repo's functions
    expected = 1.0                                    # the number in the paper / ledger claim
    emit("S1_example", ["C-EXAMPLE"], {"value": value, "expected": expected}, abs(value - expected) < 1e-6)


if __name__ == "__main__":
    for fn in [check_example]:
        try:
            fn()
        except Exception as e:                        # a crashed check is a failed check, not a skipped one
            emit(fn.__name__, [], {"error": f"{type(e).__name__}: {e}"}, False)
