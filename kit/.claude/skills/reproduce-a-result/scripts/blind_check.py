"""Freeze an implementation, then score it against the authors' code.

    python blind_check.py freeze  <folder>    # before anyone looks at the authors' code
    python blind_check.py compare <folder>    # afterwards, once reference.py exists

The folder holds implementation.py and cases.py (FUNCTION, CASES, RTOL, ATOL), and for compare also reference.py.
`compare` refuses to run if a frozen file changed. It writes score.json. Needs only Python; numpy is used if present.
"""
from __future__ import annotations

import copy
import datetime
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path

FROZEN = ("implementation.py", "cases.py")


def digest(f: Path) -> str:
    return hashlib.sha256(f.read_bytes()).hexdigest()


def load(f: Path):
    sys.path.insert(0, str(f.parent))
    spec = importlib.util.spec_from_file_location(f"_kit_{f.stem}", f)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod                    # dataclasses need the module to be registered
    spec.loader.exec_module(mod)
    return mod


def plain(x):
    """numpy and pandas values as plain Python ones."""
    if hasattr(x, "to_numpy"):
        x = x.to_numpy()
    if hasattr(x, "tolist"):
        x = x.tolist()
    if isinstance(x, dict):
        return {str(k): plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [plain(v) for v in x]
    return x


def diff(a, b, rtol: float, atol: float, at: str = "output") -> str | None:
    """The first difference between the expected value a and the value b, or None."""
    num = (int, float, complex)
    if isinstance(a, bool) or isinstance(b, bool) or not (isinstance(a, num) and isinstance(b, num)):
        if isinstance(a, dict) and isinstance(b, dict):
            if set(a) != set(b):
                return f"{at}: expected keys {sorted(a)}, got {sorted(b)}"
            return next((d for k in a if (d := diff(a[k], b[k], rtol, atol, f"{at}[{k!r}]"))), None)
        if isinstance(a, list) and isinstance(b, list):
            if len(a) != len(b):
                return f"{at}: expected length {len(a)}, got {len(b)}"
            return next((d for i, (x, y) in enumerate(zip(a, b)) if (d := diff(x, y, rtol, atol, f"{at}[{i}]"))), None)
        return None if type(a) is type(b) and a == b else f"{at}: expected {a!r}, got {b!r}"
    if a == b or (a != a and b != b):               # equal, or both NaN
        return None
    gap = abs(a - b)
    if math.isfinite(gap) and gap <= max(atol, rtol * abs(a)):
        return None
    return f"{at}: expected {a!r}, got {b!r}"


def freeze(d: Path) -> int:
    if (d / "frozen.json").exists():
        print("Already frozen. Start a new folder for a new attempt.")
        return 1
    if (d / "reference.py").exists():
        print("reference.py is already here, so this would not be a blind test. Start a new folder.")
        return 1
    missing = [f for f in FROZEN if not (d / f).exists()]
    if missing:
        print("Missing:", ", ".join(missing))
        return 1
    cases = load(d / "cases.py")
    if not cases.CASES:
        print("cases.py has no CASES.")
        return 1
    if not callable(getattr(load(d / "implementation.py"), cases.FUNCTION, None)):
        print(f"implementation.py has no function {cases.FUNCTION}.")
        return 1
    rec = {"frozen_at": datetime.datetime.now().isoformat(timespec="seconds"), "sha256": {f: digest(d / f) for f in FROZEN}}
    (d / "frozen.json").write_text(json.dumps(rec, indent=2), encoding="utf-8")
    print(f"Frozen: {cases.FUNCTION}, {len(cases.CASES)} cases.")
    return 0


def compare(d: Path) -> int:
    if not (d / "frozen.json").exists():
        print("Not frozen yet. Run freeze first.")
        return 1
    rec = json.loads((d / "frozen.json").read_text(encoding="utf-8"))
    changed = [f for f, h in rec["sha256"].items() if not (d / f).exists() or digest(d / f) != h]
    if changed:
        print("Changed after the freeze, so there is no score:", ", ".join(changed))
        return 1
    if not (d / "reference.py").exists():
        print("Missing: reference.py")
        return 1
    cases = load(d / "cases.py")
    mine = getattr(load(d / "implementation.py"), cases.FUNCTION)
    theirs = getattr(load(d / "reference.py"), cases.FUNCTION)
    rtol, atol = getattr(cases, "RTOL", 1e-6), getattr(cases, "ATOL", 1e-9)
    rows = []
    for c in cases.CASES:
        row = {"id": c["id"]}
        try:
            want = plain(theirs(**copy.deepcopy(c["inputs"])))
        except Exception as e:                      # noqa: BLE001
            row.update(result="not scored", why=f"the authors' code failed: {type(e).__name__}: {e}")
        else:
            try:
                d1 = diff(want, plain(mine(**copy.deepcopy(c["inputs"]))), rtol, atol)
                row.update(result="differs" if d1 else "match", **({"why": d1} if d1 else {}))
            except Exception as e:                  # noqa: BLE001
                row.update(result="differs", why=f"the implementation failed: {type(e).__name__}: {e}")
        rows.append(row)
        print(f"{row['result']:>10}  {row['id']}" + (f"  ({row['why'][:200]})" if "why" in row else ""))
    scored = [r for r in rows if r["result"] != "not scored"]
    out = {"function": cases.FUNCTION, "matched": sum(r["result"] == "match" for r in rows), "scored": len(scored),
           "not_scored": len(rows) - len(scored), "rtol": rtol, "atol": atol, "frozen_at": rec["frozen_at"], "cases": rows}
    (d / "score.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"SCORE: {out['matched']} of {out['scored']} cases match the authors' code"
          + (f" ({out['not_scored']} not scored)" if out["not_scored"] else ""))
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("freeze", "compare"):
        sys.exit(__doc__)
    sys.exit({"freeze": freeze, "compare": compare}[sys.argv[1]](Path(sys.argv[2]).resolve()))
