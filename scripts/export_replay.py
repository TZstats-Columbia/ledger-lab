"""Export a finished build as the front page's replay: site/example/run.json plus the kit files.

    python scripts/export_replay.py workspaces/<project id> [--keys 1]

The replay keeps the build's own events (stage starts, steps with their items, the model's reasoning, waits and the
plain "what happened" results), with times relative to the start, and the run's statistics. Nothing is invented: the
front page plays exactly what the run logged.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lab"))
import pipeline as P  # noqa: E402

START_TEXT = {
    "extract": "The agent starts reading. Each part of the paper becomes ledger items with quotes; then the code, then checks.",
    "challenge": "A second agent now attacks the ledger, a few claims at a time, looking for claims the evidence does not carry.",
    "adjudicate": "Each challenge is now settled against the paper, the code and the checks.",
    "render": "The ledger is turned into the transfer kit.",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--keys", type=int, default=1)
    ap.add_argument("--out", default=str(ROOT / "site" / "example"))
    a = ap.parse_args()
    root = Path(a.project).resolve()
    P.WORKSPACES = root.parent
    p = P.Project(root.name)
    st = p.state()
    t2s = {v: k for k, v in P.STAGE_TITLES.items()}
    evs = [json.loads(x) for x in (root / "events.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    # the last complete build: from the last "▶ Read and check" to the "✓ Package the kit" after it
    starts = [i for i, e in enumerate(evs) if e["kind"] == "stage" and e["msg"].startswith("▶ " + P.STAGE_TITLES["extract"])]
    if not starts:
        sys.exit("no build in this project's events")
    evs = evs[starts[-1]:]
    end = next((i for i, e in enumerate(evs) if e["kind"] == "result" and (e.get("data") or {}).get("stage") == "render"), None)
    if end is None:
        sys.exit("the build did not finish (no Package result)")
    evs = evs[:end + 1]
    t0 = dt.datetime.fromisoformat(evs[0]["t"])
    usage = st.get("usage") or {}
    stage_tok = {s: (usage.get(s) or {}).get("prompt", 0) + (usage.get(s) or {}).get("completion", 0) for s in P.BUILD_STAGES}
    # tokens are booked per stage; spread each stage's total over its events so the counter climbs as it did
    order, cur = [], None
    for e in evs:
        if e["kind"] == "stage" and e["msg"].startswith("▶"):
            cur = t2s.get(e["msg"][2:].replace(" (resuming)", "").strip(), cur)
        order.append(cur)
    per_stage_n = {s: sum(1 for x in order if x == s) for s in P.BUILD_STAGES}
    seen = {s: 0 for s in P.BUILD_STAGES}
    done_before = 0
    out, last_stage = [], None
    for e, s in zip(evs, order):
        if s != last_stage and last_stage is not None:
            done_before += stage_tok.get(last_stage, 0)
        last_stage = s
        seen[s] = seen.get(s, 0) + 1
        tok = done_before + int(stage_tok.get(s, 0) * seen[s] / max(1, per_stage_n.get(s, 1)))
        rec = {"s": round((dt.datetime.fromisoformat(e["t"]) - t0).total_seconds()), "clock": e["t"][11:19], "tok": tok}
        k, d = e["kind"], e.get("data") or {}
        if k == "stage" and e["msg"].startswith("▶"):
            rec.update(k="start", m=START_TEXT.get(s, ""), d={"stage": s})
        elif k == "step":
            rec.update(k="step", m=e["msg"], d=d)
        elif k == "think":
            rec.update(k="think", m=e["msg"][:260] + ("…" if len(e["msg"]) > 260 else ""), d={"model": d.get("model")})
        elif k == "wait":
            rec.update(k="wait", m=e["msg"])
        elif k == "result":
            rec.update(k="result", m=e["msg"], d=d)
        else:
            continue
        out.append(rec)
    stats = P.run_stats(p)
    minutes = sum((st["stages"].get(s) or {}).get("minutes") or 0 for s in P.BUILD_STAGES)
    meta = {"title": (P._ledger(p).get("paper") or {}).get("title") or st.get("name"), "paper_url": st.get("paper_url"),
            "code_url": st.get("code_url"), "commit": st.get("commit"), "paper_chars": st.get("paper_chars"),
            "code_files": st.get("code_files"), "minutes": round(minutes, 1), "keys": a.keys,
            "date": t0.strftime("%-d %B %Y")}
    dest = Path(a.out)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "run.json").write_text(json.dumps({"meta": meta, "events": out, "stats": stats}, ensure_ascii=False),
                                   encoding="utf-8")
    for f in P.KIT_FILES:
        if (p.k / f).exists():
            shutil.copy(p.k / f, dest / f)
    print(f"wrote {dest / 'run.json'}: {len(out)} events, {minutes:.1f} min, {stats['spent']['build_tokens']:,} tokens; "
          f"kit files: {', '.join(f for f in P.KIT_FILES if (dest / f).exists())}")


if __name__ == "__main__":
    main()
