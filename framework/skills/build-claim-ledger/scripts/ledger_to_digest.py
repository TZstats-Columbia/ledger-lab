"""Turn a claim ledger into the method digest that the reproduction agents read.

    python .claude/skills/build-claim-ledger/scripts/ledger_to_digest.py output/knowledge/ledger.yaml
writes output/knowledge/method_digest.md next to the ledger (the whole paper).

    ... ledger_to_digest.py output/knowledge/ledger.yaml --focus C-OP,C-FRC,A-OP --out <file>
writes a focused digest: only claims and assumptions whose ids start with one of the
prefixes, and the author questions that block one of them. Notation and the summary are
kept whole. Use it when the whole digest is too long for the model that reads it; the
prefixes are a declared, reviewable choice (eval/<task>/knowledge.yaml).

The digest is a re-arrangement of the ledger, never an addition to it: every line
ends with the ledger id it comes from, and nothing outside the ledger is written.
Only the schema's fields are used, so this works for any paper.
"""
import argparse
import sys
from pathlib import Path

import yaml

ESTABLISHED = {"PROVEN", "SHOWN", "CODE_FACT", "MEASURED", "DERIVED", "AUTHOR_ATTESTED"}
NOT_ESTABLISHED = {"ASSERTED", "CONTESTED"}

ap = argparse.ArgumentParser()
ap.add_argument("ledger")
ap.add_argument("--focus", default="", help="comma-separated id prefixes, e.g. C-OP,C-FRC,A-OP")
ap.add_argument("--out", default=None)
args = ap.parse_args()
src = Path(args.ledger)
L = yaml.safe_load(src.read_text(encoding="utf-8"))
FOCUS = tuple(x.strip() for x in args.focus.split(",") if x.strip())


def in_focus(i):
    return not FOCUS or i.startswith(FOCUS)


L["claims"] = [c for c in L.get("claims", []) if in_focus(c["id"])]
L["assumptions"] = [a for a in L.get("assumptions", []) if in_focus(a["id"])]
L["author_questions"] = [q for q in L.get("author_questions", [])
                         if not FOCUS or any(in_focus(b) for b in q.get("blocks", []))]
P = L["paper"]


def one_line(s):
    return " ".join(str(s).split())


def claim_line(c):
    q = f" ({one_line(c['qualifier'])})" if c.get("qualifier") else ""
    return f"- {one_line(c['text'])}{q} [{c['id']}, {c['status']}]"


def section(title, lines, intro=None):
    if not lines:
        return []
    out = [f"## {title}", ""]
    if intro:
        out += [intro, ""]
    return out + lines + [""]


claims = L.get("claims", [])
est = [c for c in claims if c["status"] in ESTABLISHED]

out = [
    f"# Method digest: {P['title']}",
    "",
    f"*{P['id']} · code {P['code']} @ `{P['commit']}`*",
    "",
    "Generated from the claim ledger. Every line ends with the ledger id it comes from and that item's status. "
    "Nothing here goes beyond the ledger."
    + (f" Focused on the ledger items whose ids start with {', '.join(FOCUS)}." if FOCUS else ""),
    "",
]

mech = (L.get("transfer_card") or {}).get("mechanism")
if mech and "<" not in mech:
    out += section("In brief", [one_line(mech)])

out += section("Notation", [f"- `{k}`: {one_line(v)}" for k, v in (L.get("notation") or {}).items()])

out += section(
    "How the method works",
    [claim_line(c) for c in est if c["kind"] in ("design", "computational")],
    "In the order the method runs.",
)
out += section("Theory", [claim_line(c) for c in est if c["kind"] == "theorem"])
out += section("Results the method should reproduce", [claim_line(c) for c in est if c["kind"] == "empirical"])
out += section(
    "Scope and recommendations",
    [claim_line(c) for c in est if c["kind"] in ("scope", "recommendation", "interpretive")],
)

req = []
for a in L.get("assumptions", []):
    br = f" Without it: {one_line(a['breaks'])}" if a.get("breaks") else ""
    req.append(f"- {one_line(a['text'])}{br} [{a['id']}, {a['origin']}]")
out += section("Requirements: assumptions you must respect", req,
               "Explicit ones are stated by the paper; implicit ones are what the code or experiments rely on without saying so.")

fails = []
for c in est:
    for f in c.get("fails_when") or []:
        fails.append(f"- {one_line(f)} [{c['id']}]")
out += section("Where it fails", fails)

open_pts = []
for q in L.get("author_questions", []):
    if q.get("answer"):
        open_pts.append(f"- {one_line(q['question'])} Answer ({q.get('answered_by') or 'author'}): {one_line(q['answer'])} [{q['id']}]")
    else:
        open_pts.append(f"- {one_line(q['question'])} Use this unless told otherwise: {one_line(q['default_if_unanswered'])} [{q['id']}]")
out += section("Open points and what to assume", open_pts)

out += section(
    "Not established: do not rely on these",
    [f"- {one_line(c['text'])} [{c['id']}, {c['status']}]" for c in claims if c["status"] in NOT_ESTABLISHED],
    "The paper says these, but a check failed, a challenge stands, or there is no support.",
)

dst = Path(args.out) if args.out else src.parent / "method_digest.md"
dst.parent.mkdir(parents=True, exist_ok=True)
dst.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
print("wrote", dst, f"({len(est)} established claims, {len(L.get('assumptions', []))} assumptions, "
      f"{dst.stat().st_size} chars)")
