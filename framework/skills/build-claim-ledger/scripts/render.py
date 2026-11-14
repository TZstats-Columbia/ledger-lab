"""Render a claim ledger into the two human-facing artifacts.

  python .claude/skills/build-claim-ledger/scripts/render.py output/knowledge/ledger.yaml
writes, next to the ledger:
  author-questions.md  - the filtered packet sent to the paper's author
  transfer-card.md     - paper-agnostic method summary for method transfer
"""
import sys
from pathlib import Path

import yaml

src = Path(sys.argv[1])
L = yaml.safe_load(src.read_text(encoding="utf-8"))
by_id = {x["id"]: x for k in ("assumptions", "claims", "challenges", "measured") for x in L.get(k, [])}
order = {"high": 0, "medium": 1, "low": 2}

# --- author packet -------------------------------------------------------------
n_ch = len(L["challenges"])
n_self = sum(1 for c in L["challenges"] if c["resolution"] != "to_author" and not c.get("author_question"))
qs = sorted(L["author_questions"], key=lambda q: order.get(q.get("priority", "low"), 3))
out = [
    f"# Questions for the authors: {L['paper']['title']}",
    "",
    f"*{L['paper']['id']}, code commit `{L['paper']['commit']}`*",
    "",
    f"We extracted {len(L['claims'])} claims and {len(L['assumptions'])} assumptions from the paper and code, "
    f"then had an adversarial reviewer challenge them ({n_ch} challenges). {n_self} challenges were settled from the paper, "
    f"the code, or our own re-runs. The {len(qs)} questions below are what remains: things only you can settle. "
    "Each has a default we will apply if it goes unanswered, so short answers are fine.",
    "",
]
for i, q in enumerate(qs, 1):
    out += [
        f"## {i}. [{q.get('priority', '').upper()}] {q['id']}",
        "",
        q["question"],
        "",
        f"- **Why we can't settle it ourselves:** {q['why_not_resolvable']}",
        f"- **Answer format:** {q['answer_format']}",
        f"- **If unanswered we will:** {q['default_if_unanswered']}",
        f"- **Affects:** " + ", ".join(f"`{b}`" for b in q["blocks"]),
        "",
    ]
(src.parent / "author-questions.md").write_text("\n".join(out), encoding="utf-8")

# --- transfer card -----------------------------------------------------------------
T = L.get("transfer_card", {})
def refs(text):
    return text
card = [f"# Transfer card: {L['paper']['title']}", "",
        "A summary of the method with the paper's notation stripped out, for deciding whether it transfers to a new problem. "
        "Every line points back to a ledger id.", ""]
for key, title in [("mechanism", "Mechanism"), ("inputs_contract", "What you must have"),
                   ("invariants_to_preserve", "Invariants"), ("validity_gate", "Go / no-go gate"),
                   ("expected_gain", "Expected gain"), ("cheapest_near_optimal", "Cheapest near-optimal option"),
                   ("known_failure_regimes", "Known failure regimes"), ("diagnostics", "Diagnostics to run")]:
    v = T.get(key)
    if v is None:
        continue
    card += [f"## {title}", ""]
    card += [f"- {x}" for x in v] if isinstance(v, list) else [v.strip()]
    card.append("")
card += ["## Load-bearing assumptions", "", "| id | assumption | origin | testable |", "|---|---|---|---|"]
for a in L["assumptions"]:
    card.append(f"| {a['id']} | {a['text']} | {a['origin']} | {a['testable']} |")
card += ["", "## What is established vs not", "", "| status | claims |", "|---|---|"]
groups = {}
for c in L["claims"]:
    groups.setdefault(c["status"], []).append(c["id"])
for s in ["PROVEN", "SHOWN", "DERIVED", "MEASURED", "CODE_FACT", "AUTHOR_ATTESTED", "ASSERTED", "CONTESTED"]:
    if s in groups:
        card.append(f"| {s} | {', '.join(groups[s])} |")
(src.parent / "transfer-card.md").write_text("\n".join(card) + "\n", encoding="utf-8")
print("wrote", src.parent / "author-questions.md", "and", src.parent / "transfer-card.md")
