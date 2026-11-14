"""Validate a ledger against the schema and check referential integrity + line-drawing stats (from consulting-ledger)."""
import json, sys
from collections import Counter
from pathlib import Path
import yaml
from jsonschema import Draft202012Validator

here = Path(__file__).parent
ledger = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
schema = json.load(open(here.parent / "schema" / "ledger.schema.json", encoding="utf-8"))
errs = sorted(Draft202012Validator(schema).iter_errors(ledger), key=lambda e: e.path)
for e in errs:
    print("SCHEMA:", list(e.path), e.message[:160])
ids = {x["id"] for k in ("assumptions", "claims", "challenges", "author_questions", "measured") for x in ledger.get(k, [])}
bad = []
for c in ledger["claims"]:
    for d in c.get("depends_on", []) + c.get("challenges", []):
        if d not in ids: bad.append((c["id"], d))
for x in ledger["challenges"]:
    if x["target"] not in ids: bad.append((x["id"], x["target"]))
    if x.get("author_question") and x["author_question"] not in ids: bad.append((x["id"], x["author_question"]))
for q in ledger["author_questions"]:
    for b in q["blocks"]:
        if b not in ids: bad.append((q["id"], b))
for b in bad: print("DANGLING:", b)
st = Counter(c["status"] for c in ledger["claims"])
print("claims:", len(ledger["claims"]), dict(st))
print("assumptions:", Counter(a["origin"] for a in ledger["assumptions"]))
res = Counter(x["resolution"] for x in ledger["challenges"])
print("challenges:", len(ledger["challenges"]), dict(res))
print("author questions:", len(ledger["author_questions"]), Counter(q["priority"] for q in ledger["author_questions"]))
sys.exit(1 if errs or bad else 0)
